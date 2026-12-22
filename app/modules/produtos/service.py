from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import BinaryIO, cast
from urllib.parse import urlparse
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from app.core import storage
from app.core.exceptions import ErroCampo, NaoEncontradoError, ValidacaoError
from app.modules.classificacoes.models import TipoProduto
from app.modules.classificacoes.schemas import ItemPublicoResponse, Lista
from app.modules.classificacoes.service import ClassificacaoService
from app.modules.produtos.models import Arquivo, FinalidadeArquivo, Produto, ProdutoImagem
from app.modules.produtos.repository import ArquivoRepository, BuscaProdutoRepository, ProdutoRepository
from app.modules.produtos.schemas import (
    LOJAS,
    AcaoResponse,
    ArquivoResponse,
    ImagemAdminResponse,
    ImagemResponse,
    ProdutoAdminResponse,
    ProdutoArquivoResponse,
    ProdutoEntrada,
    ProdutoOrigemResponse,
    ProdutoResponse,
    ProdutoResumoResponse,
    ReferenciaResponse,
)
from app.modules.trabalhos.schemas import FiltrosResponse, OpcaoFiltroResponse
from app.shared.busca import Ordem, ParametrosBusca, tem_termo_positivo
from app.shared.pagination import CriterioResponse, PaginaBusca, ParametrosPaginacao
from app.shared.referencia import referencia_produto

MB = 1024 * 1024
VALIDADE_SEM_USO = timedelta(hours=24)

# finalidade -> (formatos aceitos ou None para qualquer um, limite em bytes)
_REGRAS: dict[FinalidadeArquivo, tuple[frozenset[str] | None, int]] = {
    FinalidadeArquivo.programa_executavel: (frozenset({"exe", "msi", "zip", "dmg", "appimage"}), 200 * MB),
    FinalidadeArquivo.documento_pdf: (frozenset({"pdf"}), 50 * MB),
    FinalidadeArquivo.outro: (None, 200 * MB),
    FinalidadeArquivo.imagem: (frozenset({"png", "jpg", "jpeg", "webp"}), 5 * MB),
}
_TIPOS_MIME = {
    "pdf": "application/pdf",
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "webp": "image/webp",
    "exe": "application/vnd.microsoft.portable-executable",
    "msi": "application/x-msi",
    "zip": "application/zip",
    "dmg": "application/x-apple-diskimage",
}


def _assinatura_valida(formato: str, inicio: bytes) -> bool:
    match formato:
        case "pdf":
            return inicio.startswith(b"%PDF-")
        case "png":
            return inicio.startswith(b"\x89PNG\r\n\x1a\n")
        case "jpg" | "jpeg":
            return inicio.startswith(b"\xff\xd8\xff")
        case "webp":
            return inicio[:4] == b"RIFF" and inicio[8:12] == b"WEBP"
        case _:
            return True


_FINALIDADE_DA_REGRA = {
    "programa_executavel": FinalidadeArquivo.programa_executavel,
    "documento_pdf": FinalidadeArquivo.documento_pdf,
    "outro": FinalidadeArquivo.outro,
}
_PREFIXO_API = "/api/v1"


@dataclass(frozen=True)
class ArquivoProdutoParaEnvio:
    caminho: Path
    nome: str
    tipo_mime: str
    inline: bool
    """Só PDF pedido com `exibir` e imagens abrem no navegador."""


def _nome_base(nome: str) -> str:
    return PurePosixPath(PureWindowsPath(nome).name).name


def _resposta(arquivo: Arquivo) -> ArquivoResponse:
    return ArquivoResponse(
        id=arquivo.id,
        finalidade=arquivo.finalidade,
        nome=arquivo.nome_original,
        formato=arquivo.formato,
        tamanho_bytes=arquivo.tamanho_bytes,
        sha256=arquivo.sha256,
    )


def _resumo_produto(produto: Produto, origem: ProdutoOrigemResponse) -> ProdutoResumoResponse:
    return ProdutoResumoResponse(
        id=produto.id,
        nome=produto.nome,
        tipo=ItemPublicoResponse(id=produto.tipo_produto.id, nome=produto.tipo_produto.nome),
        descricao=produto.descricao,
        trabalho=origem,
    )


class ProdutoService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.arquivos = ArquivoRepository(session)
        self.produtos = ProdutoRepository(session)
        self.busca = BuscaProdutoRepository(session)
        self.classificacoes = ClassificacaoService(session)

    async def receber_arquivo(
        self, finalidade: FinalidadeArquivo, nome: str | None, fluxo: BinaryIO
    ) -> ArquivoResponse:
        """Valida formato, tamanho e assinatura, guarda no volume e registra os metadados."""
        nome_original = _nome_base(nome or "")[:255]
        if not nome_original:
            raise ValidacaoError([ErroCampo("arquivo", "Informe o arquivo.")])
        formato = nome_original.rpartition(".")[2].lower() if "." in nome_original else ""
        formatos, limite = _REGRAS[finalidade]
        if formatos is not None and formato not in formatos:
            aceitos = ", ".join(sorted(formatos))
            raise ValidacaoError([ErroCampo("arquivo", f"Formato não aceito. Envie um arquivo: {aceitos}.")])

        arquivo_id = uuid4()
        tamanho, sha256, inicio = await storage.gravar(arquivo_id, fluxo, limite)
        try:
            if tamanho == 0 or not _assinatura_valida(formato, inicio):
                raise ValidacaoError([ErroCampo("arquivo", "O conteúdo não corresponde ao formato do arquivo.")])
            arquivo = Arquivo(
                id=arquivo_id,
                finalidade=finalidade,
                nome_original=nome_original,
                formato=formato[:20],
                tipo_mime=_TIPOS_MIME.get(formato, "application/octet-stream"),
                tamanho_bytes=tamanho,
                sha256=sha256,
            )
            await self.arquivos.incluir_arquivo(arquivo)
            await self.session.commit()
        except BaseException:
            await self.session.rollback()
            await storage.remover([arquivo_id])
            raise
        resposta = _resposta(arquivo)
        await self._limpar_sem_uso()
        return resposta

    async def conferir_arquivo(
        self, arquivo_id: UUID, finalidade: FinalidadeArquivo, campo: str, ignorar_trabalho_id: UUID | None = None
    ) -> ErroCampo | None:
        """Erro de campo se o arquivo não existe, tem outra finalidade ou já pertence a outro item."""
        encontrados = await self.arquivos.obter_arquivos([arquivo_id])
        if not encontrados:
            return ErroCampo(campo, "Arquivo não encontrado. Envie-o novamente.")
        if encontrados[0].finalidade is not finalidade:
            return ErroCampo(campo, "O arquivo foi enviado com outra finalidade.")
        if await self.arquivos.arquivo_em_uso(arquivo_id, ignorar_trabalho_id):
            return ErroCampo(campo, "O arquivo já está em uso por outro item.")
        return None

    async def _limpar_sem_uso(self) -> None:
        """Remove arquivos sem uso há mais de 24 horas e os do disco sem registro (R8). Dispensa agendador."""
        limite = datetime.now(UTC) - VALIDADE_SEM_USO
        sem_uso = await self.arquivos.arquivos_sem_uso(limite)
        no_disco = {arquivo_id: mtime for arquivo_id, mtime in (await storage.listar()).items()}
        registrados = {arquivo.id for arquivo in await self.arquivos.obter_arquivos(list(no_disco))}
        sem_registro = [
            arquivo_id
            for arquivo_id, mtime in no_disco.items()
            if arquivo_id not in registrados and mtime < limite.timestamp()
        ]
        if sem_uso:
            await self.arquivos.excluir_arquivos(sem_uso)
            await self.session.commit()
        await storage.remover([*sem_uso, *sem_registro])

    async def validar_produtos(
        self, entradas: Sequence[ProdutoEntrada], trabalho_id: UUID | None
    ) -> tuple[list[ErroCampo], dict[UUID, Produto]]:
        """Confere regra, tipo, arquivos e ids sem gravar nada. Devolve também os produtos atuais do trabalho."""
        existentes = (
            {produto.id: produto for produto in await self.produtos.produtos_do_trabalho(trabalho_id)}
            if trabalho_id is not None
            else {}
        )
        tipos = await self.classificacoes.obter_existentes(
            Lista.tipos_produto, list({entrada.tipo_produto_id for entrada in entradas})
        )
        pedidos = [
            arquivo_id
            for entrada in entradas
            for arquivo_id in (
                getattr(entrada, "arquivo_id", None),
                *(imagem.arquivo_id for imagem in entrada.imagens),
            )
            if arquivo_id is not None
        ]
        encontrados = {arquivo.id: arquivo for arquivo in await self.arquivos.obter_arquivos(pedidos)}
        em_uso = await self.arquivos.arquivos_em_uso(pedidos)

        erros: list[ErroCampo] = []
        ids_vistos: set[UUID] = set()
        arquivos_vistos: set[UUID] = set()

        def conferir(campo: str, arquivo_id: UUID, finalidade: FinalidadeArquivo, proprios: set[UUID]) -> None:
            arquivo = encontrados.get(arquivo_id)
            if arquivo is None:
                erros.append(ErroCampo(campo, "Arquivo não encontrado. Envie-o novamente."))
            elif arquivo.finalidade is not finalidade:
                erros.append(ErroCampo(campo, "O arquivo foi enviado com outra finalidade."))
            elif arquivo_id in arquivos_vistos or (arquivo_id in em_uso and arquivo_id not in proprios):
                erros.append(ErroCampo(campo, "O arquivo já está em uso por outro item."))
            arquivos_vistos.add(arquivo_id)

        for posicao, entrada in enumerate(entradas):
            base = f"produtos.{posicao}"
            tipo = tipos.get(entrada.tipo_produto_id)
            if tipo is None:
                erros.append(ErroCampo(f"{base}.tipo_produto_id", "Item não encontrado na lista."))
            elif cast(TipoProduto, tipo).regra.value != entrada.regra:
                erros.append(ErroCampo(f"{base}.regra", "A regra não corresponde ao tipo de produto escolhido."))

            produto_id: UUID | None = getattr(entrada, "id", None)
            atual = None
            if produto_id is not None:
                atual = existentes.get(produto_id)
                if atual is None:
                    erros.append(ErroCampo(f"{base}.id", "Produto não encontrado neste trabalho."))
                elif produto_id in ids_vistos:
                    erros.append(ErroCampo(f"{base}.id", "Produto repetido."))
                ids_vistos.add(produto_id)
            proprios = (
                {item for item in (atual.arquivo_id, *(imagem.arquivo_id for imagem in atual.imagens)) if item}
                if atual is not None
                else set()
            )

            arquivo_id: UUID | None = getattr(entrada, "arquivo_id", None)
            if arquivo_id is not None:
                conferir(f"{base}.arquivo_id", arquivo_id, _FINALIDADE_DA_REGRA[entrada.regra], proprios)
            for indice, imagem in enumerate(entrada.imagens):
                conferir(f"{base}.imagens.{indice}.arquivo_id", imagem.arquivo_id, FinalidadeArquivo.imagem, proprios)
        return erros, existentes

    async def sincronizar_produtos(
        self, trabalho_id: UUID, entradas: Sequence[ProdutoEntrada]
    ) -> tuple[list[ErroCampo], list[UUID]]:
        """Cria, atualiza e remove os produtos do trabalho. Não faz `commit()`.

        Devolve os erros de validação e os arquivos que deixaram de ser usados, para o chamador apagá-los depois
        do `commit()`.
        """
        erros, existentes = await self.validar_produtos(entradas, trabalho_id)
        if erros:
            return erros, []
        a_remover: list[UUID] = []
        mantidos: set[UUID] = set()
        for ordem, entrada in enumerate(entradas):
            produto_id: UUID | None = getattr(entrada, "id", None)
            valores = {
                "tipo_produto_id": entrada.tipo_produto_id,
                "nome": entrada.nome,
                "descricao": entrada.descricao,
                "link": getattr(entrada, "link", None),
                "arquivo_id": getattr(entrada, "arquivo_id", None),
                "plataforma": entrada.plataforma,
                "versao": entrada.versao,
                "licenca": entrada.licenca,
                "data": entrada.data,
                "instrucoes": list(entrada.instrucoes),
                "ordem": ordem,
            }
            if produto_id is None:
                produto = Produto(trabalho_id=trabalho_id, **valores, imagens=[])
                self.produtos.incluir(produto)
            else:
                produto = existentes[produto_id]
                mantidos.add(produto_id)
                if produto.arquivo_id is not None and produto.arquivo_id != valores["arquivo_id"]:
                    a_remover.append(produto.arquivo_id)
                for campo, valor in valores.items():
                    setattr(produto, campo, valor)
            # Imagem com o mesmo arquivo é reaproveitada: a restrição de unicidade impede apagar e recriar na mesma
            # gravação.
            atuais = {imagem.arquivo_id: imagem for imagem in produto.imagens}
            novas: list[ProdutoImagem] = []
            for posicao, dados in enumerate(entrada.imagens):
                imagem = atuais.pop(dados.arquivo_id, None) or ProdutoImagem(arquivo_id=dados.arquivo_id)
                imagem.texto_alternativo = dados.texto_alternativo
                imagem.ordem = posicao
                novas.append(imagem)
            a_remover.extend(atuais)
            produto.imagens = novas
        for produto_id, produto in existentes.items():
            if produto_id not in mantidos:
                if produto.arquivo_id is not None:
                    a_remover.append(produto.arquivo_id)
                a_remover.extend(imagem.arquivo_id for imagem in produto.imagens)
                await self.produtos.excluir(produto)
        await self.session.flush()
        return [], a_remover

    async def arquivos_do_trabalho(self, trabalho_id: UUID) -> list[UUID]:
        """Arquivos de todos os produtos e imagens do trabalho, para removê-los depois de excluí-lo."""
        arquivos: list[UUID] = []
        for produto in await self.produtos.produtos_do_trabalho(trabalho_id):
            if produto.arquivo_id is not None:
                arquivos.append(produto.arquivo_id)
            arquivos.extend(imagem.arquivo_id for imagem in produto.imagens)
        return arquivos

    async def listar_admin(self, trabalho_id: UUID) -> list[ProdutoAdminResponse]:
        return [
            ProdutoAdminResponse(
                id=produto.id,
                regra=produto.tipo_produto.regra.value,
                tipo_produto_id=produto.tipo_produto_id,
                tipo_produto=ItemPublicoResponse(id=produto.tipo_produto.id, nome=produto.tipo_produto.nome),
                nome=produto.nome,
                descricao=produto.descricao,
                link=produto.link,
                arquivo_id=produto.arquivo_id,
                arquivo=_resposta(produto.arquivo) if produto.arquivo else None,
                licenca=produto.licenca,
                plataforma=produto.plataforma,
                versao=produto.versao,
                data=produto.data,
                instrucoes=produto.instrucoes,
                imagens=[
                    ImagemAdminResponse(
                        id=imagem.id,
                        arquivo_id=imagem.arquivo_id,
                        arquivo=_resposta(imagem.arquivo),
                        texto_alternativo=imagem.texto_alternativo,
                    )
                    for imagem in produto.imagens
                ],
            )
            for produto in await self.produtos.produtos_do_trabalho(trabalho_id)
        ]

    async def resumos_do_trabalho(self, origem: ProdutoOrigemResponse) -> list[ProdutoResumoResponse]:
        return [_resumo_produto(produto, origem) for produto in await self.produtos.produtos_do_trabalho(origem.id)]

    async def buscar(
        self, parametros: ParametrosBusca, paginacao: ParametrosPaginacao
    ) -> PaginaBusca[ProdutoResumoResponse]:
        ordem = parametros.ordem
        if ordem is Ordem.relevancia and not tem_termo_positivo(parametros):
            ordem = Ordem.recentes
        produtos, total = await self.busca.buscar(parametros, ordem, paginacao.offset, paginacao.tamanho)
        return PaginaBusca[ProdutoResumoResponse](
            itens=[
                _resumo_produto(
                    produto,
                    ProdutoOrigemResponse(
                        id=produto.trabalho.id, titulo=produto.trabalho.titulo, ano=produto.trabalho.ano
                    ),
                )
                for produto in produtos
            ],
            total=total,
            pagina=paginacao.pagina,
            tamanho=paginacao.tamanho,
            criterios=[
                CriterioResponse(operador=criterio.operador, campo=criterio.campo, termo=criterio.termo)
                for criterio in parametros.criterios
            ],
            filtros=parametros.filtros_aplicados(),
        )

    async def filtros(self, parametros: ParametrosBusca) -> FiltrosResponse:
        """Contagens de produtos; `com_produto` traz o total de produtos que atendem à busca."""
        contados = await self.busca.contar_filtros(parametros)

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
            com_produto=contados.total,
        )

    async def obter_publico(self, produto_id: UUID) -> ProdutoResponse:
        produto = await self.produtos.obter_publico(produto_id)
        if produto is None:
            # Produto de trabalho oculto e inexistente produzem a mesma resposta.
            raise NaoEncontradoError("Produto não encontrado.")
        trabalho = produto.trabalho
        tipo = produto.tipo_produto
        regra = tipo.regra.value
        endereco_arquivo = f"{_PREFIXO_API}/produtos/{produto.id}/arquivo"
        acoes: list[AcaoResponse] = []
        match regra:
            case "sistema_web" if produto.link:
                acoes.append(AcaoResponse(tipo="acessar_sistema", url=produto.link))
            case "aplicativo_movel" if produto.link:
                loja = LOJAS.get(urlparse(produto.link).hostname or "")
                acoes.append(AcaoResponse(tipo="abrir_loja", url=produto.link, loja=loja))
            case "programa_executavel" if produto.arquivo:
                acoes.append(AcaoResponse(tipo="baixar_programa", url=endereco_arquivo))
            case "documento_pdf" if produto.arquivo:
                acoes.append(AcaoResponse(tipo="ver_pdf", url=f"{endereco_arquivo}?exibir=true"))
                acoes.append(AcaoResponse(tipo="baixar_pdf", url=endereco_arquivo))
            case "outro":
                if produto.link:
                    acoes.append(AcaoResponse(tipo="abrir_link", url=produto.link))
                if produto.arquivo:
                    acoes.append(AcaoResponse(tipo="baixar_arquivo", url=endereco_arquivo))
        referencia = referencia_produto(
            trabalho.autores,
            produto.nome,
            produto.versao,
            produto.data.year if produto.data else trabalho.ano,
            tipo.nome,
        )
        return ProdutoResponse(
            id=produto.id,
            nome=produto.nome,
            tipo=ItemPublicoResponse(id=tipo.id, nome=tipo.nome),
            descricao=produto.descricao,
            trabalho=ProdutoOrigemResponse(id=trabalho.id, titulo=trabalho.titulo, ano=trabalho.ano),
            autoria=trabalho.autores,
            data=produto.data,
            versao=produto.versao,
            licenca=produto.licenca,
            plataforma=produto.plataforma,
            instrucoes=produto.instrucoes,
            imagens=[
                ImagemResponse(
                    id=imagem.id,
                    texto_alternativo=imagem.texto_alternativo,
                    url=f"{_PREFIXO_API}/produtos/{produto.id}/imagens/{imagem.id}",
                )
                for imagem in produto.imagens
            ],
            referencia=ReferenciaResponse(texto=referencia.texto, destaque=referencia.destaque),
            arquivo=ProdutoArquivoResponse(
                nome=produto.arquivo.nome_original,
                formato=produto.arquivo.formato,
                tamanho_bytes=produto.arquivo.tamanho_bytes,
                sha256=produto.arquivo.sha256 if regra == "programa_executavel" else None,
            )
            if produto.arquivo
            else None,
            acoes=acoes,
        )

    async def obter_arquivo_publico(self, produto_id: UUID, exibir: bool = False) -> ArquivoProdutoParaEnvio:
        produto = await self.produtos.obter_publico(produto_id)
        if produto is None or produto.arquivo is None:
            raise NaoEncontradoError("Arquivo não encontrado.")
        arquivo = produto.arquivo
        return ArquivoProdutoParaEnvio(
            storage.caminho(arquivo.id), arquivo.nome_original, arquivo.tipo_mime, exibir and arquivo.formato == "pdf"
        )

    async def obter_imagem_publica(self, produto_id: UUID, imagem_id: UUID) -> ArquivoProdutoParaEnvio:
        imagem = await self.produtos.obter_imagem_publica(produto_id, imagem_id)
        if imagem is None:
            raise NaoEncontradoError("Imagem não encontrada.")
        arquivo = imagem.arquivo
        return ArquivoProdutoParaEnvio(storage.caminho(arquivo.id), arquivo.nome_original, arquivo.tipo_mime, True)
