from collections.abc import Sequence
from typing import Any, cast
from uuid import UUID

from sqlalchemy import ColumnElement, collate, exists, func, literal, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.classificacoes.models import (
    COLLATION,
    ItemLista,
    LinhaPesquisa,
    LocalEstudo,
    Orientador,
    Tematica,
    TipoProducao,
    TipoProduto,
)
from app.modules.produtos.models import Produto
from app.modules.trabalhos.models import Trabalho, trabalho_tematicas

# Colunas que usam cada lista. Trabalhos ocultos também contam (FR-020).
_COLUNAS_DE_USO: dict[type[ItemLista], list[Any]] = {
    TipoProducao: [Trabalho.tipo_producao_id],
    Tematica: [Trabalho.tematica_principal_id, trabalho_tematicas.c.tematica_id],
    LinhaPesquisa: [Trabalho.linha_pesquisa_id],
    LocalEstudo: [Trabalho.local_id],
    TipoProduto: [Produto.tipo_produto_id],
    Orientador: [Trabalho.orientador_id, Trabalho.coorientador_id],
}


def _chave_nome(expressao: ColumnElement[str]) -> ColumnElement[str]:
    """Mesma expressão do índice único: lower(nome COLLATE "pt-BR-x-icu")."""
    return func.lower(collate(expressao, COLLATION))


class ClassificacaoRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def listar(self, modelo: type[ItemLista]) -> Sequence[ItemLista]:
        consulta = select(modelo).order_by(collate(modelo.nome, COLLATION), modelo.id)
        return (await self.session.execute(consulta)).scalars().all()

    async def obter(self, modelo: type[ItemLista], item_id: UUID) -> ItemLista | None:
        return await self.session.get(modelo, item_id)

    async def obter_varios(self, modelo: type[ItemLista], ids: Sequence[UUID]) -> Sequence[ItemLista]:
        if not ids:
            return []
        return (await self.session.execute(select(modelo).where(modelo.id.in_(ids)))).scalars().all()

    async def nome_existe(self, modelo: type[ItemLista], nome: str, ignorar_id: UUID | None = None) -> bool:
        condicoes = [_chave_nome(cast("ColumnElement[str]", modelo.nome)) == _chave_nome(literal(nome))]
        if ignorar_id:
            condicoes.append(modelo.id != ignorar_id)
        consulta = select(exists().where(*condicoes))
        return bool((await self.session.execute(consulta)).scalar())

    async def incluir(self, item: ItemLista) -> ItemLista:
        self.session.add(item)
        await self.session.flush()
        return item

    async def atualizar(self) -> None:
        await self.session.flush()

    async def excluir(self, item: ItemLista) -> None:
        await self.session.delete(item)
        await self.session.flush()

    async def contar_usos(self, modelo: type[ItemLista], ids: Sequence[UUID]) -> dict[UUID, int]:
        usos: dict[UUID, int] = dict.fromkeys(ids, 0)
        if not ids:
            return usos
        for coluna in _COLUNAS_DE_USO[modelo]:
            consulta = select(coluna, func.count()).where(coluna.in_(ids)).group_by(coluna)
            for item_id, quantidade in (await self.session.execute(consulta)).all():
                usos[item_id] += quantidade
        return usos
