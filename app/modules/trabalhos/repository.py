from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from sqlalchemy import ColumnElement, collate, func, insert, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.modules.classificacoes.models import COLLATION, LocalEstudo, Orientador, Tematica
from app.modules.produtos.models import Produto
from app.modules.trabalhos.models import Trabalho, trabalho_tematicas
from app.shared.busca import Ordem, ParametrosBusca

_CARGA_RESUMO = (
    selectinload(Trabalho.tipo_producao),
    selectinload(Trabalho.orientador),
    selectinload(Trabalho.tematica_principal),
    selectinload(Trabalho.local),
)
_CARGA_COMPLETA = (
    *_CARGA_RESUMO,
    selectinload(Trabalho.coorientador),
    selectinload(Trabalho.linha_pesquisa),
    selectinload(Trabalho.tematicas_secundarias),
    selectinload(Trabalho.arquivo),
)
_QUANTIDADE_PRODUTOS = (
    select(func.count(Produto.id)).where(Produto.trabalho_id == Trabalho.id).correlate(Trabalho).scalar_subquery()
)


@dataclass(frozen=True)
class LinhaResumo:
    trabalho: Trabalho
    quantidade_produtos: int


@dataclass(frozen=True)
class Semelhantes:
    tematica: int
    local: int
    orientacao: int


def condicao_visivel() -> ColumnElement[bool]:
    """Única condição de visibilidade; toda consulta pública parte dela (FR-013)."""
    return Trabalho.visivel.is_(True)


def _consulta_palavra(palavra: str) -> ColumnElement[Any]:
    return func.plainto_tsquery("portuguese", func.normalizar_busca(palavra))


def _condicao_todos_os_campos(palavra: str) -> ColumnElement[bool]:
    consulta = _consulta_palavra(palavra)
    return or_(
        # Palavras sem valor de busca ("de", "para") não restringem o resultado.
        func.numnode(consulta) == 0,
        Trabalho.busca.op("@@")(consulta),
        Trabalho.tematica_principal.has(Tematica.busca.op("@@")(consulta)),
        Trabalho.tematicas_secundarias.any(Tematica.busca.op("@@")(consulta)),
        Trabalho.local.has(LocalEstudo.busca.op("@@")(consulta)),
        Trabalho.orientador.has(Orientador.busca.op("@@")(consulta)),
        Trabalho.coorientador.has(Orientador.busca.op("@@")(consulta)),
        Trabalho.produtos.any(Produto.busca.op("@@")(consulta)),
    )


def _da_tematica(ids: Sequence[UUID]) -> ColumnElement[bool]:
    """Temática principal ou secundária (FR-029)."""
    return or_(Trabalho.tematica_principal_id.in_(ids), Trabalho.tematicas_secundarias.any(Tematica.id.in_(ids)))


def _palavras(parametros: ParametrosBusca) -> list[str]:
    return [palavra for criterio in parametros.criterios for palavra in criterio.termo.split()]


def condicoes_busca(parametros: ParametrosBusca) -> list[ColumnElement[bool]]:
    condicoes = [condicao_visivel(), *(_condicao_todos_os_campos(palavra) for palavra in _palavras(parametros))]
    if parametros.tematica_id:
        condicoes.append(_da_tematica(parametros.tematica_id))
    if parametros.local_id:
        condicoes.append(Trabalho.local_id.in_(parametros.local_id))
    if parametros.orientador_id:
        # Só a orientação; a coorientação não entra no filtro (FR-011).
        condicoes.append(Trabalho.orientador_id.in_(parametros.orientador_id))
    return condicoes


def _ordenacao(parametros: ParametrosBusca, ordem: Ordem) -> list[ColumnElement[Any]]:
    if ordem is Ordem.titulo:
        return [collate(Trabalho.titulo, COLLATION).asc(), Trabalho.id.asc()]
    palavras = _palavras(parametros)
    if ordem is Ordem.relevancia and palavras:
        consulta = _consulta_palavra(palavras[0])
        for palavra in palavras[1:]:
            consulta = consulta.op("||")(_consulta_palavra(palavra))
        return [func.ts_rank(Trabalho.busca, consulta).desc(), Trabalho.id.asc()]
    return [Trabalho.ano.desc(), Trabalho.criado_em.desc(), Trabalho.id.asc()]


class TrabalhoRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def incluir(self, trabalho: Trabalho, secundarias_ids: Sequence[UUID]) -> Trabalho:
        self.session.add(trabalho)
        await self.session.flush()
        if secundarias_ids:
            linhas = [{"trabalho_id": trabalho.id, "tematica_id": tematica_id} for tematica_id in secundarias_ids]
            await self.session.execute(insert(trabalho_tematicas), linhas)
        return trabalho

    async def obter_admin(self, trabalho_id: UUID) -> Trabalho | None:
        return await self._obter(Trabalho.id == trabalho_id)

    async def obter_publico(self, trabalho_id: UUID) -> Trabalho | None:
        return await self._obter(Trabalho.id == trabalho_id, condicao_visivel())

    async def buscar(
        self, parametros: ParametrosBusca, ordem: Ordem, offset: int, limite: int
    ) -> tuple[list[LinhaResumo], int]:
        condicoes = condicoes_busca(parametros)
        consulta = (
            select(Trabalho, _QUANTIDADE_PRODUTOS, func.count().over())
            .where(*condicoes)
            .options(*_CARGA_RESUMO)
            .order_by(*_ordenacao(parametros, ordem))
            .offset(offset)
            .limit(limite)
        )
        linhas = (await self.session.execute(consulta)).all()
        if linhas:
            return [LinhaResumo(linha[0], linha[1]) for linha in linhas], linhas[0][2]
        # Página além da última: a janela não traz o total.
        return [], await self._contar(*condicoes)

    async def contar_semelhantes(self, trabalho: Trabalho) -> Semelhantes:
        return Semelhantes(
            tematica=await self._contar(condicao_visivel(), _da_tematica([trabalho.tematica_principal_id])),
            local=await self._contar(condicao_visivel(), Trabalho.local_id == trabalho.local_id),
            orientacao=await self._contar(condicao_visivel(), Trabalho.orientador_id == trabalho.orientador_id),
        )

    async def relacionados(self, trabalho: Trabalho, limite: int = 3) -> list[LinhaResumo]:
        consulta = (
            select(Trabalho, _QUANTIDADE_PRODUTOS)
            .where(condicao_visivel(), _da_tematica([trabalho.tematica_principal_id]), Trabalho.id != trabalho.id)
            .options(*_CARGA_RESUMO)
            .order_by(*_ordenacao(ParametrosBusca(), Ordem.recentes))
            .limit(limite)
        )
        return [LinhaResumo(linha[0], linha[1]) for linha in (await self.session.execute(consulta)).all()]

    async def _obter(self, *condicoes: ColumnElement[bool]) -> Trabalho | None:
        consulta = (
            select(Trabalho).where(*condicoes).options(*_CARGA_COMPLETA).execution_options(populate_existing=True)
        )
        return (await self.session.execute(consulta)).scalar_one_or_none()

    async def _contar(self, *condicoes: ColumnElement[bool]) -> int:
        consulta = select(func.count()).select_from(Trabalho).where(*condicoes)
        return (await self.session.execute(consulta)).scalar_one()
