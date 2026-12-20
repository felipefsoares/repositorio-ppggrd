from collections.abc import AsyncIterator
from uuid import uuid4

import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import SessionLocal
from app.main import app
from app.modules.contas.models import Conta, PerfilConta
from app.modules.contas.schemas import ContaCreate
from app.modules.contas.service import ContaService

SENHA_TESTE = "senha-de-teste-123"


@pytest_asyncio.fixture
async def client() -> AsyncIterator[AsyncClient]:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as cliente:
        yield cliente


@pytest_asyncio.fixture
async def db() -> AsyncIterator[AsyncSession]:
    """Sessão usada só para conferir o estado do banco depois das chamadas à API."""
    async with SessionLocal() as session:
        yield session


@pytest_asyncio.fixture
async def auth_headers(client: AsyncClient) -> AsyncIterator[dict[str, str]]:
    email = f"teste-{uuid4().hex}@example.com"
    async with SessionLocal() as session:
        await ContaService(session).criar(
            ContaCreate(nome="Conta de teste", email=email, perfil=PerfilConta.equipe, senha=SENHA_TESTE)
        )
    resposta = await client.post("/api/v1/auth/login", json={"email": email, "senha": SENHA_TESTE})
    assert resposta.status_code == 200
    yield {"Authorization": f"Bearer {resposta.json()['access_token']}"}
    async with SessionLocal() as session:
        await session.execute(delete(Conta).where(Conta.email == email))
        await session.commit()
