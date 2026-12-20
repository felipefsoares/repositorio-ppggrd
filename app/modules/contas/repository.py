from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.contas.models import Conta


class ContaRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def obter_por_id(self, conta_id: UUID) -> Conta | None:
        return await self.session.get(Conta, conta_id)

    async def obter_por_email(self, email: str) -> Conta | None:
        resultado = await self.session.execute(select(Conta).where(Conta.email == email.lower()))
        return resultado.scalar_one_or_none()

    async def incluir(self, conta: Conta) -> Conta:
        self.session.add(conta)
        await self.session.flush()
        return conta
