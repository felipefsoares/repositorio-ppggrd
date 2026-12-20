from uuid import UUID, uuid4

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.classificacoes.models import Orientador
from app.modules.classificacoes.schemas import ItemResponse

URL = "/api/v1/admin/listas/orientadores"


async def _nome_no_banco(db: AsyncSession, item_id: UUID) -> str | None:
    db.expire_all()
    return await db.scalar(select(Orientador.nome).where(Orientador.id == item_id))


async def test_ciclo_orientador(client: AsyncClient, db: AsyncSession, auth_headers: dict[str, str]) -> None:
    nome = f"Orientador Teste {uuid4().hex[:8]}"
    novo_nome = f"{nome} Renomeado"

    criado = await client.post(URL, json={"nome": nome}, headers=auth_headers)
    assert criado.status_code == 201
    assert criado.headers["content-type"].startswith("application/json")
    item = ItemResponse.model_validate(criado.json())
    assert item.nome == nome
    assert await _nome_no_banco(db, item.id) == nome

    try:
        editado = await client.put(f"{URL}/{item.id}", json={"nome": novo_nome}, headers=auth_headers)
        assert editado.status_code == 200
        assert ItemResponse.model_validate(editado.json()).nome == novo_nome
        assert await _nome_no_banco(db, item.id) == novo_nome
    finally:
        excluido = await client.delete(f"{URL}/{item.id}", headers=auth_headers)

    assert excluido.status_code == 204
    assert await _nome_no_banco(db, item.id) is None
