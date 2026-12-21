from datetime import UTC, datetime
from decimal import Decimal
from typing import cast
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ErroCampo, NaoEncontradoError, ValidacaoError
from app.modules.classificacoes.models import ItemLista, LocalEstudo
from app.modules.classificacoes.schemas import ItemPublicoResponse, Lista
from app.modules.classificacoes.service import ClassificacaoService
from app.modules.trabalhos.models import Trabalho
from app.modules.trabalhos.repository import LinhaResumo, TrabalhoRepository
from app.modules.trabalhos.schemas import (
    FUSO,
    FonteResponse,
    ReferenciaResponse,
    SemelhantesResponse,
    TrabalhoAdminResponse,
    TrabalhoCreate,
    TrabalhoResponse,
    TrabalhoResumoResponse,
)
from app.shared.busca import Ordem, ParametrosBusca, tem_termo_positivo
from app.shared.pagination import CriterioResponse, PaginaBusca, ParametrosPaginacao
from app.shared.referencia import referencia_trabalho


def _item(item: ItemLista) -> ItemPublicoResponse:
    return ItemPublicoResponse(id=item.id, nome=item.nome)


def _numero(valor: Decimal | None) -> float | None:
    return None if valor is None else float(valor)


def _decimal(valor: float | None) -> Decimal | None:
    return None if valor is None else Decimal(str(round(valor, 6)))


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


class TrabalhoService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repository = TrabalhoRepository(session)
        self.classificacoes = ClassificacaoService(session)

    async def conferir_referencias(self, dados: TrabalhoCreate) -> tuple[list[ErroCampo], LocalEstudo | None]:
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

    async def cadastrar(self, dados: TrabalhoCreate) -> TrabalhoAdminResponse:
        erros, local = await self.conferir_referencias(dados)
        if erros or local is None:
            raise ValidacaoError(erros)
        latitude, longitude = _decimal(dados.latitude), _decimal(dados.longitude)
        if latitude is None:
            latitude, longitude = local.latitude, local.longitude
        agora = datetime.now(UTC)
        trabalho = Trabalho(
            **dados.model_dump(exclude={"latitude", "longitude", "tematicas_secundarias_ids"}),
            latitude=latitude,
            longitude=longitude,
            visivel=True,
            criado_em=agora,
            atualizado_em=agora,
        )
        await self.repository.incluir(trabalho, dados.tematicas_secundarias_ids)
        await self.session.commit()
        return await self.obter_admin(trabalho.id)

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
            problema=trabalho.problema,
            objetivos=trabalho.objetivos,
            resultados=trabalho.resultados,
            relevancia=trabalho.relevancia,
            visivel=trabalho.visivel,
            criado_em=trabalho.criado_em,
            atualizado_em=trabalho.atualizado_em,
        )

    async def buscar(
        self, parametros: ParametrosBusca, paginacao: ParametrosPaginacao
    ) -> PaginaBusca[TrabalhoResumoResponse]:
        ordem = parametros.ordem
        if ordem is Ordem.relevancia and not tem_termo_positivo(parametros):
            ordem = Ordem.recentes
        linhas, total = await self.repository.buscar(parametros, ordem, paginacao.offset, paginacao.tamanho)
        filtros = {
            "tematica_id": parametros.tematica_id,
            "local_id": parametros.local_id,
            "orientador_id": parametros.orientador_id,
        }
        return PaginaBusca[TrabalhoResumoResponse](
            itens=[_resumo(linha) for linha in linhas],
            total=total,
            pagina=paginacao.pagina,
            tamanho=paginacao.tamanho,
            criterios=[
                CriterioResponse(operador=criterio.operador, campo=criterio.campo, termo=criterio.termo)
                for criterio in parametros.criterios
            ],
            filtros={nome: valor for nome, valor in filtros.items() if valor},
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
            relacionados=[_resumo(linha) for linha in relacionados],
        )
