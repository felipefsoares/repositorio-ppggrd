from collections.abc import Sequence
from datetime import datetime
from uuid import UUID

from sqlalchemy import delete, exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.produtos.models import Arquivo, Produto, ProdutoImagem
from app.modules.trabalhos.models import Trabalho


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
