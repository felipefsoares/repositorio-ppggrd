from collections.abc import Sequence
from datetime import datetime
from uuid import UUID

from sqlalchemy import delete, exists, select, union
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.modules.produtos.models import Arquivo, Produto, ProdutoImagem
from app.modules.trabalhos.models import Trabalho
from app.modules.trabalhos.repository import condicao_visivel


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
