from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import (
    ColumnElement,
    Select,
    Text,
    and_,
    cast,
    collate,
    delete,
    distinct,
    exists,
    func,
    literal_column,
    or_,
    select,
    union,
    union_all,
)
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.modules.classificacoes.models import (
    COLLATION,
    LinhaPesquisa,
    LocalEstudo,
    Orientador,
    Tematica,
    TipoProducao,
    TipoProduto,
)
from app.modules.produtos.models import Arquivo, Produto, ProdutoImagem
from app.modules.trabalhos.models import Trabalho, trabalho_tematicas
from app.modules.trabalhos.repository import (
    OpcaoContada,
    condicao_criterios,
    condicao_palavra,
    condicao_visivel,
    condicoes_classificacao,
    condicoes_periodo,
    palavras_positivas,
)
from app.shared.busca import Campo, Criterio, Ordem, ParametrosBusca

_CAMPOS_DO_PRODUTO = (Campo.todos, Campo.produto)
_GRUPOS_PRODUTO = ("ano", "tipo_producao", "tematica", "linha_pesquisa", "orientador", "local", "tipo_produto")


@dataclass(frozen=True)
class FiltrosProdutoContados:
    grupos: dict[str, list[OpcaoContada]]
    total: int


def _consulta_palavra(palavra: str) -> ColumnElement[Any]:
    return func.plainto_tsquery("portuguese", func.normalizar_busca(palavra))


def _condicao_criterio_produto(criterio: Criterio) -> ColumnElement[bool]:
    """`todos` e `produto` olham só `produtos.busca`; os demais campos valem para o trabalho de origem (R7)."""
    condicoes: list[ColumnElement[bool]] = []
    for palavra in criterio.termo.split():
        if criterio.campo in _CAMPOS_DO_PRODUTO:
            consulta = _consulta_palavra(palavra)
            condicoes.append(or_(func.numnode(consulta) == 0, Produto.busca.op("@@")(consulta)))
        else:
            condicoes.append(condicao_palavra(criterio.campo, palavra))
    return and_(*condicoes)


def _condicoes_base(parametros: ParametrosBusca) -> list[ColumnElement[bool]]:
    condicoes = [condicao_visivel(), *condicoes_periodo(parametros)]
    criterios = condicao_criterios(parametros.criterios, _condicao_criterio_produto)
    if criterios is not None:
        condicoes.append(criterios)
    return condicoes


def _condicoes_grupos(parametros: ParametrosBusca, ignorar: str | None = None) -> list[ColumnElement[bool]]:
    condicoes = condicoes_classificacao(parametros, ignorar)
    if parametros.tipo_produto_id and ignorar != "tipo_produto":
        condicoes.append(Produto.tipo_produto_id.in_(parametros.tipo_produto_id))
    return condicoes


def _ordenacao(parametros: ParametrosBusca, ordem: Ordem) -> list[ColumnElement[Any]]:
    if ordem is Ordem.titulo:
        return [collate(Produto.nome, COLLATION).asc(), Produto.id.asc()]
    palavras = palavras_positivas(parametros)
    if ordem is Ordem.relevancia and palavras:
        consulta = _consulta_palavra(palavras[0])
        for palavra in palavras[1:]:
            consulta = consulta.op("||")(_consulta_palavra(palavra))
        return [func.ts_rank(Produto.busca, consulta).desc(), Produto.id.asc()]
    return [Trabalho.ano.desc(), Trabalho.criado_em.desc(), Produto.ordem.asc(), Produto.id.asc()]


class ArquivoRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def incluir_arquivo(self, arquivo: Arquivo) -> Arquivo:
        self.session.add(arquivo)
        await self.session.flush()
        return arquivo

    async def obter_arquivos(self, ids: Sequence[UUID]) -> Sequence[Arquivo]:
        if not ids:
            return []
        return (await self.session.execute(select(Arquivo).where(Arquivo.id.in_(ids)))).scalars().all()

    async def arquivo_em_uso(self, arquivo_id: UUID, ignorar_trabalho_id: UUID | None = None) -> bool:
        """Cada arquivo pertence a um só trabalho, produto ou imagem."""
        trabalho = Trabalho.arquivo_id == arquivo_id
        if ignorar_trabalho_id is not None:
            trabalho = trabalho & (Trabalho.id != ignorar_trabalho_id)
        consulta = select(
            exists().where(trabalho)
            | exists().where(Produto.arquivo_id == arquivo_id)
            | exists().where(ProdutoImagem.arquivo_id == arquivo_id)
        )
        return bool((await self.session.execute(consulta)).scalar())

    async def arquivos_em_uso(self, ids: Sequence[UUID]) -> set[UUID]:
        """Dos ids informados, os que já pertencem a um trabalho, produto ou imagem."""
        if not ids:
            return set()
        consultas = (
            select(Trabalho.arquivo_id).where(Trabalho.arquivo_id.in_(ids)),
            select(Produto.arquivo_id).where(Produto.arquivo_id.in_(ids)),
            select(ProdutoImagem.arquivo_id).where(ProdutoImagem.arquivo_id.in_(ids)),
        )
        return set((await self.session.execute(union(*consultas))).scalars().all())

    async def arquivos_sem_uso(self, antes_de: datetime) -> list[UUID]:
        """Enviados há mais de um dia e nunca associados a um trabalho, produto ou imagem."""
        consulta = select(Arquivo.id).where(
            Arquivo.criado_em < antes_de,
            ~exists().where(Trabalho.arquivo_id == Arquivo.id),
            ~exists().where(Produto.arquivo_id == Arquivo.id),
            ~exists().where(ProdutoImagem.arquivo_id == Arquivo.id),
        )
        return list((await self.session.execute(consulta)).scalars().all())

    async def excluir_arquivos(self, ids: Sequence[UUID]) -> None:
        if ids:
            await self.session.execute(delete(Arquivo).where(Arquivo.id.in_(ids)))


_CARGA_PRODUTO = (
    selectinload(Produto.tipo_produto),
    selectinload(Produto.arquivo),
    selectinload(Produto.imagens).selectinload(ProdutoImagem.arquivo),
)


class ProdutoRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def produtos_do_trabalho(self, trabalho_id: UUID) -> list[Produto]:
        """Produtos na ordem do formulário, com tipo, arquivo e imagens."""
        consulta = (
            select(Produto)
            .where(Produto.trabalho_id == trabalho_id)
            .options(*_CARGA_PRODUTO)
            .order_by(Produto.ordem, Produto.id)
            .execution_options(populate_existing=True)
        )
        return list((await self.session.execute(consulta)).scalars().all())

    def incluir(self, produto: Produto) -> None:
        self.session.add(produto)

    async def excluir(self, produto: Produto) -> None:
        await self.session.delete(produto)

    async def obter_publico(self, produto_id: UUID) -> Produto | None:
        """Só produtos de trabalho visível; oculto e inexistente são indistinguíveis."""
        consulta = (
            select(Produto)
            .join(Trabalho, Trabalho.id == Produto.trabalho_id)
            .where(Produto.id == produto_id, condicao_visivel())
            .options(*_CARGA_PRODUTO, selectinload(Produto.trabalho))
            .execution_options(populate_existing=True)
        )
        return (await self.session.execute(consulta)).scalar_one_or_none()

    async def obter_imagem_publica(self, produto_id: UUID, imagem_id: UUID) -> ProdutoImagem | None:
        consulta = (
            select(ProdutoImagem)
            .join(Produto, Produto.id == ProdutoImagem.produto_id)
            .join(Trabalho, Trabalho.id == Produto.trabalho_id)
            .where(ProdutoImagem.id == imagem_id, Produto.id == produto_id, condicao_visivel())
            .options(selectinload(ProdutoImagem.arquivo))
        )
        return (await self.session.execute(consulta)).scalar_one_or_none()


class BuscaProdutoRepository:
    """Busca de produtos: só produtos de trabalhos visíveis; as contagens são de produtos, não de trabalhos (R6)."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def buscar(
        self, parametros: ParametrosBusca, ordem: Ordem, offset: int, limite: int
    ) -> tuple[list[Produto], int]:
        condicoes = [*_condicoes_base(parametros), *_condicoes_grupos(parametros)]
        consulta = (
            select(Produto, func.count().over())
            .join(Trabalho, Trabalho.id == Produto.trabalho_id)
            .where(*condicoes)
            .options(selectinload(Produto.tipo_produto), selectinload(Produto.trabalho))
            .order_by(*_ordenacao(parametros, ordem))
            .offset(offset)
            .limit(limite)
        )
        linhas = (await self.session.execute(consulta)).all()
        if linhas:
            return [linha[0] for linha in linhas], linhas[0][1]
        # Página além da última: a janela não traz o total.
        total = select(func.count()).select_from(Produto).join(Trabalho, Trabalho.id == Produto.trabalho_id)
        return [], (await self.session.execute(total.where(*condicoes))).scalar_one()

    async def contar_filtros(self, parametros: ParametrosBusca) -> FiltrosProdutoContados:
        """Contagem de produtos por opção; cada grupo aplica os filtros dos demais, nunca o próprio."""
        base = (
            select(Produto.id)
            .join(Trabalho, Trabalho.id == Produto.trabalho_id)
            .where(*_condicoes_base(parametros))
            .cte("base")
            .prefix_with("MATERIALIZED")
        )

        def partida(*selecao: Any) -> Select[Any]:
            return (
                select(*selecao)
                .select_from(Produto.__table__.join(base, base.c.id == Produto.id))
                .join(Trabalho, Trabalho.id == Produto.trabalho_id)
            )

        def contar(grupo: str, valor: Any, rotulo: Any, *juncoes: tuple[Any, ColumnElement[bool]]) -> Select[Any]:
            consulta = partida(
                literal_column(f"'{grupo}'").label("grupo"),
                cast(valor, Text).label("valor"),
                cast(rotulo, Text).label("rotulo"),
                func.count(distinct(Produto.id)).label("quantidade"),
            )
            for tabela, condicao in juncoes:
                consulta = consulta.join(tabela, condicao)
            return consulta.where(*_condicoes_grupos(parametros, ignorar=grupo)).group_by(valor, rotulo)

        pares_tematica = union(
            select(Trabalho.id.label("trabalho_id"), Trabalho.tematica_principal_id.label("tematica_id")),
            select(trabalho_tematicas.c.trabalho_id, trabalho_tematicas.c.tematica_id),
        ).subquery("pares_tematica")
        por_tematica = (
            partida(
                literal_column("'tematica'").label("grupo"),
                cast(Tematica.id, Text).label("valor"),
                Tematica.nome.label("rotulo"),
                func.count(distinct(Produto.id)).label("quantidade"),
            )
            .join(pares_tematica, pares_tematica.c.trabalho_id == Trabalho.id)
            .join(Tematica, Tematica.id == pares_tematica.c.tematica_id)
            .where(*_condicoes_grupos(parametros, ignorar="tematica"))
            .group_by(Tematica.id, Tematica.nome)
        )
        total = partida(
            literal_column("'total'").label("grupo"),
            literal_column("''").label("valor"),
            literal_column("''").label("rotulo"),
            func.count(distinct(Produto.id)).label("quantidade"),
        ).where(*_condicoes_grupos(parametros))
        contagens = union_all(
            contar("ano", Trabalho.ano, Trabalho.ano),
            contar(
                "tipo_producao",
                TipoProducao.id,
                TipoProducao.nome,
                (TipoProducao, TipoProducao.id == Trabalho.tipo_producao_id),
            ),
            por_tematica,
            contar(
                "linha_pesquisa",
                LinhaPesquisa.id,
                LinhaPesquisa.nome,
                (LinhaPesquisa, LinhaPesquisa.id == Trabalho.linha_pesquisa_id),
            ),
            contar("orientador", Orientador.id, Orientador.nome, (Orientador, Orientador.id == Trabalho.orientador_id)),
            contar("local", LocalEstudo.id, LocalEstudo.nome, (LocalEstudo, LocalEstudo.id == Trabalho.local_id)),
            contar(
                "tipo_produto",
                TipoProduto.id,
                TipoProduto.nome,
                (TipoProduto, TipoProduto.id == Produto.tipo_produto_id),
            ),
            total,
        ).subquery("contagens")
        consulta = select(contagens).order_by(
            contagens.c.grupo, collate(contagens.c.rotulo, COLLATION), contagens.c.valor
        )
        grupos: dict[str, list[OpcaoContada]] = {nome: [] for nome in _GRUPOS_PRODUTO}
        quantidade_total = 0
        for grupo, valor, rotulo, quantidade in (await self.session.execute(consulta)).all():
            if grupo == "total":
                quantidade_total = quantidade
            else:
                grupos[grupo].append(OpcaoContada(valor, rotulo, quantidade))
        grupos["ano"].sort(key=lambda opcao: int(opcao.valor), reverse=True)
        await self._acrescentar_selecionadas(grupos, parametros)
        return FiltrosProdutoContados(grupos, quantidade_total)

    async def _acrescentar_selecionadas(
        self, grupos: dict[str, list[OpcaoContada]], parametros: ParametrosBusca
    ) -> None:
        """Opções já selecionadas continuam aparecendo, mesmo com zero resultados."""
        for ano in parametros.ano:
            if str(ano) not in {opcao.valor for opcao in grupos["ano"]}:
                grupos["ano"].append(OpcaoContada(str(ano), str(ano), 0))
        grupos["ano"].sort(key=lambda opcao: int(opcao.valor), reverse=True)
        listas: dict[str, tuple[Any, list[UUID]]] = {
            "tipo_producao": (TipoProducao, parametros.tipo_producao_id),
            "tematica": (Tematica, parametros.tematica_id),
            "linha_pesquisa": (LinhaPesquisa, parametros.linha_pesquisa_id),
            "orientador": (Orientador, parametros.orientador_id),
            "local": (LocalEstudo, parametros.local_id),
            "tipo_produto": (TipoProduto, parametros.tipo_produto_id),
        }
        for grupo, (modelo, selecionados) in listas.items():
            presentes = {opcao.valor for opcao in grupos[grupo]}
            faltantes = [item for item in selecionados if str(item) not in presentes]
            if not faltantes:
                continue
            consulta = select(modelo.id, modelo.nome).where(modelo.id.in_(faltantes))
            grupos[grupo] += [
                OpcaoContada(str(item_id), nome, 0) for item_id, nome in await self.session.execute(consulta)
            ]
            grupos[grupo].sort(key=lambda opcao: opcao.rotulo.casefold())
