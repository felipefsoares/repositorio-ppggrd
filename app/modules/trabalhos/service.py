from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, cast
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core import storage
from app.core.exceptions import ErroCampo, NaoEncontradoError, ValidacaoError
from app.modules.classificacoes.models import ItemLista, LocalEstudo
from app.modules.classificacoes.schemas import ItemPublicoResponse, Lista
from app.modules.classificacoes.service import ClassificacaoService
from app.modules.produtos.models import Arquivo, FinalidadeArquivo
from app.modules.produtos.schemas import ArquivoResponse, ProdutoOrigemResponse, ReferenciaResponse
from app.modules.produtos.service import ProdutoService
from app.modules.trabalhos.models import Trabalho
from app.modules.trabalhos.repository import LinhaResumo, TrabalhoRepository
from app.modules.trabalhos.schemas import (
    FUSO,
    ArquivoTrabalhoResponse,
    FiltrosResponse,
    FonteResponse,
    InicioResponse,
    LocalMapaResponse,
    OpcaoFiltroResponse,
    PainelResponse,
    SemelhantesResponse,
    Situacao,
    TematicaContagemResponse,
    TematicaFrequenteResponse,
    TrabalhoAdminResponse,
    TrabalhoAdminResumoResponse,
    TrabalhoBase,
    TrabalhoCreate,
    TrabalhoResponse,
    TrabalhoResumoResponse,
    TrabalhoUpdate,
)
from app.shared.busca import Ordem, ParametrosBusca, tem_termo_positivo
from app.shared.pagination import CriterioResponse, Pagina, PaginaBusca, ParametrosPaginacao
from app.shared.referencia import referencia_trabalho


def _item(item: ItemLista) -> ItemPublicoResponse:
    return ItemPublicoResponse(id=item.id, nome=item.nome)


def _numero(valor: Decimal | None) -> float | None:
    return None if valor is None else float(valor)


def _decimal(valor: float | None) -> Decimal | None:
    return None if valor is None else Decimal(str(round(valor, 6)))


def _arquivo_admin(arquivo: Arquivo | None) -> ArquivoResponse | None:
    if arquivo is None:
        return None
    return ArquivoResponse(
        id=arquivo.id,
        finalidade=arquivo.finalidade,
        nome=arquivo.nome_original,
        formato=arquivo.formato,
        tamanho_bytes=arquivo.tamanho_bytes,
        sha256=arquivo.sha256,
    )


def _arquivo_publico(trabalho: Trabalho) -> ArquivoTrabalhoResponse | None:
    if trabalho.arquivo is None:
        return None
    return ArquivoTrabalhoResponse(
        nome=trabalho.arquivo.nome_original,
        formato=trabalho.arquivo.formato,
        tamanho_bytes=trabalho.arquivo.tamanho_bytes,
        url=f"/api/v1/trabalhos/{trabalho.id}/arquivo",
    )


def _resumo(linha: LinhaResumo) -> TrabalhoResumoResponse:
    trabalho = linha.trabalho
    return TrabalhoResumoResponse(
        id=trabalho.id,
        tipo_producao=_item(trabalho.tipo_producao),
        ano=trabalho.ano,
        titulo=trabalho.titulo,
        autores=trabalho.autores,
        orientador=_item(trabalho.orientador),
        tematica_principal=_item(trabalho.tematica_principal),
        local=_item(trabalho.local),
        quantidade_produtos=linha.quantidade_produtos,
    )


@dataclass(frozen=True)
class ArquivoParaEnvio:
    caminho: Path
    nome: str
    tipo_mime: str


class TrabalhoService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repository = TrabalhoRepository(session)
        self.classificacoes = ClassificacaoService(session)
        self.produtos = ProdutoService(session)

    async def conferir_referencias(
        self, dados: TrabalhoBase, ignorar_trabalho_id: UUID | None = None
    ) -> tuple[list[ErroCampo], LocalEstudo | None]:
        """Aponta cada id inexistente no próprio campo e devolve o local, para herdar coordenadas."""
        orientadores = [("orientador_id", dados.orientador_id)]
        if dados.coorientador_id:
            orientadores.append(("coorientador_id", dados.coorientador_id))
        tematicas = [("tematica_principal_id", dados.tematica_principal_id)]
        tematicas += [
            (f"tematicas_secundarias_ids.{posicao}", tematica_id)
            for posicao, tematica_id in enumerate(dados.tematicas_secundarias_ids)
        ]
        referencias = [
            (Lista.orientadores, orientadores),
            (Lista.tipos_producao, [("tipo_producao_id", dados.tipo_producao_id)]),
            (Lista.linhas_pesquisa, [("linha_pesquisa_id", dados.linha_pesquisa_id)]),
            (Lista.tematicas, tematicas),
            (Lista.locais, [("local_id", dados.local_id)]),
        ]
        erros: list[ErroCampo] = []
        erro_arquivo = await self.produtos.conferir_arquivo(
            dados.arquivo_id, FinalidadeArquivo.documento_pdf, "arquivo_id", ignorar_trabalho_id
        )
        if erro_arquivo:
            erros.append(erro_arquivo)
        local: LocalEstudo | None = None
        for lista, campos in referencias:
            existentes = await self.classificacoes.obter_existentes(lista, [item_id for _, item_id in campos])
            erros += [
                ErroCampo(campo, "Item não encontrado na lista.")
                for campo, item_id in campos
                if item_id not in existentes
            ]
            if lista is Lista.locais:
                local = cast("LocalEstudo | None", existentes.get(dados.local_id))
        return erros, local

    @staticmethod
    def _valores(dados: TrabalhoBase, local: LocalEstudo) -> dict[str, Any]:
        """Colunas do trabalho; sem coordenadas próprias, herda as do local."""
        latitude, longitude = _decimal(dados.latitude), _decimal(dados.longitude)
        if latitude is None:
            latitude, longitude = local.latitude, local.longitude
        valores = dados.model_dump(exclude={"latitude", "longitude", "tematicas_secundarias_ids", "produtos"})
        return {**valores, "latitude": latitude, "longitude": longitude}

    async def cadastrar(self, dados: TrabalhoCreate) -> TrabalhoAdminResponse:
        erros, local = await self.conferir_referencias(dados)
        if erros or local is None:
            erros_produtos, _ = await self.produtos.validar_produtos(dados.produtos, None)
            raise ValidacaoError([*erros, *erros_produtos])
        agora = datetime.now(UTC)
        trabalho = Trabalho(**self._valores(dados, local), visivel=True, criado_em=agora, atualizado_em=agora)
        await self.repository.incluir(trabalho, dados.tematicas_secundarias_ids)
        erros_produtos, _ = await self.produtos.sincronizar_produtos(trabalho.id, dados.produtos)
        if erros_produtos:
            await self.session.rollback()
            raise ValidacaoError(erros_produtos)
        await self.session.commit()
        return await self.obter_admin(trabalho.id)

    async def editar(self, trabalho_id: UUID, dados: TrabalhoUpdate) -> TrabalhoAdminResponse:
        trabalho = await self.repository.obter_para_edicao(trabalho_id)
        if trabalho is None:
            raise NaoEncontradoError("Trabalho não encontrado.")
        erros, local = await self.conferir_referencias(dados, ignorar_trabalho_id=trabalho_id)
        if erros or local is None:
            erros_produtos, _ = await self.produtos.validar_produtos(dados.produtos, trabalho_id)
            raise ValidacaoError([*erros, *erros_produtos])
        arquivo_anterior = trabalho.arquivo_id
        await self.repository.atualizar(
            trabalho_id, {**self._valores(dados, local), "atualizado_em": datetime.now(UTC)}
        )
        await self.repository.substituir_secundarias(trabalho_id, dados.tematicas_secundarias_ids)
        erros_produtos, descartados = await self.produtos.sincronizar_produtos(trabalho_id, dados.produtos)
        if erros_produtos:
            await self.session.rollback()
            raise ValidacaoError(erros_produtos)
        await self.session.commit()
        if arquivo_anterior is not None and arquivo_anterior != dados.arquivo_id:
            descartados.append(arquivo_anterior)
        await self._descartar_arquivos(descartados)
        return await self.obter_admin(trabalho_id)

    async def alterar_visibilidade(self, trabalho_id: UUID, visivel: bool) -> TrabalhoAdminResponse:
        """Ocultar e mostrar não mudam `atualizado_em`."""
        if await self.repository.obter_admin(trabalho_id) is None:
            raise NaoEncontradoError("Trabalho não encontrado.")
        await self.repository.atualizar(trabalho_id, {"visivel": visivel})
        await self.session.commit()
        return await self.obter_admin(trabalho_id)

    async def excluir(self, trabalho_id: UUID) -> None:
        trabalho = await self.repository.obter_para_edicao(trabalho_id)
        if trabalho is None:
            raise NaoEncontradoError("Trabalho não encontrado.")
        arquivos = [trabalho.arquivo_id] if trabalho.arquivo_id is not None else []
        arquivos += await self.produtos.arquivos_do_trabalho(trabalho_id)
        await self.repository.excluir(trabalho_id)
        await self.session.commit()
        await self._descartar_arquivos(arquivos)

    async def _descartar_arquivos(self, arquivos_ids: list[UUID]) -> None:
        """Depois do `commit()`: apaga o registro e o arquivo do disco."""
        if not arquivos_ids:
            return
        await self.produtos.arquivos.excluir_arquivos(arquivos_ids)
        await self.session.commit()
        await storage.remover(arquivos_ids)

    async def listar_admin(
        self, q: str | None, situacao: Situacao, sem_coordenadas: bool, paginacao: ParametrosPaginacao
    ) -> Pagina[TrabalhoAdminResumoResponse]:
        trabalhos, total = await self.repository.listar_admin(
            q, situacao, sem_coordenadas, paginacao.offset, paginacao.tamanho
        )
        return Pagina[TrabalhoAdminResumoResponse](
            itens=[
                TrabalhoAdminResumoResponse(
                    id=trabalho.id,
                    titulo=trabalho.titulo,
                    autores=trabalho.autores,
                    ano=trabalho.ano,
                    tipo_producao=_item(trabalho.tipo_producao),
                    visivel=trabalho.visivel,
                    sem_coordenadas=trabalho.latitude is None,
                    atualizado_em=trabalho.atualizado_em,
                )
                for trabalho in trabalhos
            ],
            total=total,
            pagina=paginacao.pagina,
            tamanho=paginacao.tamanho,
        )

    async def painel(self) -> PainelResponse:
        publicados, ocultos, sem_coordenadas = await self.repository.totais_painel()
        return PainelResponse(publicados=publicados, ocultos=ocultos, sem_coordenadas=sem_coordenadas)

    async def filtros(self, parametros: ParametrosBusca) -> FiltrosResponse:
        contados = await self.repository.contar_filtros(parametros)

        def opcoes(grupo: str) -> list[OpcaoFiltroResponse]:
            return [
                OpcaoFiltroResponse(valor=opcao.valor, rotulo=opcao.rotulo, quantidade=opcao.quantidade)
                for opcao in contados.grupos[grupo]
            ]

        return FiltrosResponse(
            ano=opcoes("ano"),
            tipo_producao=opcoes("tipo_producao"),
            tematica=opcoes("tematica"),
            linha_pesquisa=opcoes("linha_pesquisa"),
            orientador=opcoes("orientador"),
            local=opcoes("local"),
            tipo_produto=opcoes("tipo_produto"),
            com_produto=contados.com_produto,
        )

    async def obter_admin(self, trabalho_id: UUID) -> TrabalhoAdminResponse:
        trabalho = await self.repository.obter_admin(trabalho_id)
        if trabalho is None:
            raise NaoEncontradoError("Trabalho não encontrado.")
        return TrabalhoAdminResponse(
            id=trabalho.id,
            titulo=trabalho.titulo,
            autores=trabalho.autores,
            ano=trabalho.ano,
            orientador_id=trabalho.orientador_id,
            orientador=_item(trabalho.orientador),
            coorientador_id=trabalho.coorientador_id,
            coorientador=_item(trabalho.coorientador) if trabalho.coorientador else None,
            tipo_producao_id=trabalho.tipo_producao_id,
            tipo_producao=_item(trabalho.tipo_producao),
            linha_pesquisa_id=trabalho.linha_pesquisa_id,
            linha_pesquisa=_item(trabalho.linha_pesquisa),
            tematica_principal_id=trabalho.tematica_principal_id,
            tematica_principal=_item(trabalho.tematica_principal),
            tematicas_secundarias_ids=[item.id for item in trabalho.tematicas_secundarias],
            tematicas_secundarias=[_item(item) for item in trabalho.tematicas_secundarias],
            palavras_chave=trabalho.palavras_chave,
            local_id=trabalho.local_id,
            local=_item(trabalho.local),
            latitude=_numero(trabalho.latitude),
            longitude=_numero(trabalho.longitude),
            resumo=trabalho.resumo,
            link_texto_completo=trabalho.link_texto_completo,
            arquivo_id=trabalho.arquivo_id,
            arquivo=_arquivo_admin(trabalho.arquivo),
            produtos=await self.produtos.listar_admin(trabalho.id),
            problema=trabalho.problema,
            objetivos=trabalho.objetivos,
            resultados=trabalho.resultados,
            relevancia=trabalho.relevancia,
            visivel=trabalho.visivel,
            criado_em=trabalho.criado_em,
            atualizado_em=trabalho.atualizado_em,
        )

    async def obter_arquivo_publico(self, trabalho_id: UUID) -> ArquivoParaEnvio:
        """PDF de um trabalho visível; oculto, inexistente ou sem PDF respondem o mesmo 404."""
        trabalho = await self.repository.obter_publico(trabalho_id)
        if trabalho is None or trabalho.arquivo is None:
            raise NaoEncontradoError("Trabalho não encontrado.")
        arquivo = trabalho.arquivo
        return ArquivoParaEnvio(storage.caminho(arquivo.id), arquivo.nome_original, arquivo.tipo_mime)

    async def buscar(
        self, parametros: ParametrosBusca, paginacao: ParametrosPaginacao
    ) -> PaginaBusca[TrabalhoResumoResponse]:
        ordem = parametros.ordem
        if ordem is Ordem.relevancia and not tem_termo_positivo(parametros):
            ordem = Ordem.recentes
        linhas, total = await self.repository.buscar(parametros, ordem, paginacao.offset, paginacao.tamanho)
        return PaginaBusca[TrabalhoResumoResponse](
            itens=[_resumo(linha) for linha in linhas],
            total=total,
            pagina=paginacao.pagina,
            tamanho=paginacao.tamanho,
            criterios=[
                CriterioResponse(operador=criterio.operador, campo=criterio.campo, termo=criterio.termo)
                for criterio in parametros.criterios
            ],
            filtros=parametros.filtros_aplicados(),
        )

    async def tematicas(self) -> list[TematicaContagemResponse]:
        return [
            TematicaContagemResponse(id=tematica_id, nome=nome, quantidade=quantidade)
            for tematica_id, nome, quantidade in await self.repository.contar_por_tematica()
        ]

    async def mapa(self) -> list[LocalMapaResponse]:
        return [
            LocalMapaResponse(
                id=ponto.local_id,
                nome=ponto.nome,
                latitude=float(ponto.latitude),
                longitude=float(ponto.longitude),
                quantidade=ponto.quantidade,
                tematica_mais_frequente=TematicaFrequenteResponse(id=ponto.tematica_id, nome=ponto.tematica_nome),
            )
            for ponto in await self.repository.pontos_mapa()
        ]

    async def inicio(self) -> InicioResponse:
        """A seção de recentes do protótipo mostra 3 cartões."""
        totais = await self.repository.totais_inicio()
        recentes = await self.buscar(ParametrosBusca(ordem=Ordem.recentes), ParametrosPaginacao(pagina=1, tamanho=3))
        return InicioResponse(
            total_trabalhos=totais.trabalhos,
            total_dissertacoes=totais.dissertacoes,
            total_locais=totais.locais,
            recentes=recentes.itens,
        )

    async def obter_publico(self, trabalho_id: UUID) -> TrabalhoResponse:
        trabalho = await self.repository.obter_publico(trabalho_id)
        if trabalho is None:
            # Oculto e inexistente produzem a mesma resposta.
            raise NaoEncontradoError("Trabalho não encontrado.")
        semelhantes = await self.repository.contar_semelhantes(trabalho)
        relacionados = await self.repository.relacionados(trabalho)
        referencia = referencia_trabalho(
            trabalho.autores,
            trabalho.titulo,
            trabalho.ano,
            trabalho.tipo_producao.natureza.value,
            trabalho.tipo_producao.nome,
            trabalho.link_texto_completo,
            datetime.now(FUSO).date(),
        )
        return TrabalhoResponse(
            id=trabalho.id,
            titulo=trabalho.titulo,
            autores=trabalho.autores,
            ano=trabalho.ano,
            tipo_producao=_item(trabalho.tipo_producao),
            linha_pesquisa=_item(trabalho.linha_pesquisa),
            tematica_principal=_item(trabalho.tematica_principal),
            tematicas_secundarias=[_item(item) for item in trabalho.tematicas_secundarias],
            orientador=_item(trabalho.orientador),
            coorientador=_item(trabalho.coorientador) if trabalho.coorientador else None,
            local=_item(trabalho.local),
            latitude=_numero(trabalho.latitude),
            longitude=_numero(trabalho.longitude),
            palavras_chave=trabalho.palavras_chave,
            resumo=trabalho.resumo,
            link_texto_completo=trabalho.link_texto_completo,
            arquivo=_arquivo_publico(trabalho),
            problema=trabalho.problema,
            objetivos=trabalho.objetivos,
            resultados=trabalho.resultados,
            relevancia=trabalho.relevancia,
            fonte=FonteResponse(
                autores=trabalho.autores,
                link=trabalho.link_texto_completo,
                cadastrado_em=trabalho.criado_em,
                atualizado_em=trabalho.atualizado_em,
            ),
            referencia=ReferenciaResponse(texto=referencia.texto, destaque=referencia.destaque),
            semelhantes=SemelhantesResponse(
                tematica=semelhantes.tematica, local=semelhantes.local, orientacao=semelhantes.orientacao
            ),
            produtos=await self.produtos.resumos_do_trabalho(
                ProdutoOrigemResponse(id=trabalho.id, titulo=trabalho.titulo, ano=trabalho.ano)
            ),
            relacionados=[_resumo(linha) for linha in relacionados],
        )
