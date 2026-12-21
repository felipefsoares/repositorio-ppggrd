from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.trabalhos.models import Trabalho
from app.modules.trabalhos.schemas import TrabalhoAdminResponse

API = "/api/v1"
PDF_MINIMO = b"%PDF-1.4\n1 0 obj\n<< >>\nendobj\ntrailer\n<< >>\n%%EOF\n"


async def _primeiro_id(client: AsyncClient, lista: str) -> str:
    resposta = await client.get(f"{API}/listas/{lista}")
    assert resposta.status_code == 200
    return str(resposta.json()[0]["id"])


async def _enviar_pdf(client: AsyncClient, headers: dict[str, str]) -> str:
    resposta = await client.post(
        f"{API}/admin/arquivos",
        data={"finalidade": "documento_pdf"},
        files={"arquivo": ("trabalho.pdf", PDF_MINIMO, "application/pdf")},
        headers=headers,
    )
    assert resposta.status_code == 201
    return str(resposta.json()["id"])


async def _linha(db: AsyncSession, trabalho_id: UUID) -> Trabalho | None:
    db.expire_all()
    return await db.scalar(select(Trabalho).where(Trabalho.id == trabalho_id))


async def test_ciclo_trabalho(client: AsyncClient, db: AsyncSession, auth_headers: dict[str, str]) -> None:
    orientador = await client.post(
        f"{API}/admin/listas/orientadores", json={"nome": f"Orientador Teste {uuid4().hex[:8]}"}, headers=auth_headers
    )
    assert orientador.status_code == 201
    orientador_id = orientador.json()["id"]
    try:
        dados: dict[str, Any] = {
            "titulo": f"Percepção de risco de inundação {uuid4().hex[:8]}",
            "autores": ["Silva, Maria"],
            "ano": 2024,
            "orientador_id": orientador_id,
            "tipo_producao_id": await _primeiro_id(client, "tipos-producao"),
            "linha_pesquisa_id": await _primeiro_id(client, "linhas-pesquisa"),
            "tematica_principal_id": await _primeiro_id(client, "tematicas"),
            "palavras_chave": ["inundação", "risco", "percepção"],
            "local_id": await _primeiro_id(client, "locais"),
            "resumo": "Estudo sobre a percepção de risco.",
            "link_texto_completo": "https://example.com/trabalho",
            "arquivo_id": await _enviar_pdf(client, auth_headers),
        }

        criado = await client.post(f"{API}/admin/trabalhos", json=dados, headers=auth_headers)
        assert criado.status_code == 201
        trabalho = TrabalhoAdminResponse.model_validate(criado.json())
        linha = await _linha(db, trabalho.id)
        assert linha is not None
        assert linha.visivel is True

        try:
            novo_titulo = f"{dados['titulo']} (revisado)"
            editado = await client.put(
                f"{API}/admin/trabalhos/{trabalho.id}", json={**dados, "titulo": novo_titulo}, headers=auth_headers
            )
            assert editado.status_code == 200
            assert TrabalhoAdminResponse.model_validate(editado.json()).titulo == novo_titulo
            linha = await _linha(db, trabalho.id)
            assert linha is not None
            assert linha.titulo == novo_titulo
            assert linha.atualizado_em > trabalho.atualizado_em
            assert isinstance(linha.atualizado_em, datetime)
        finally:
            excluido = await client.delete(f"{API}/admin/trabalhos/{trabalho.id}", headers=auth_headers)

        assert excluido.status_code == 204
        assert await _linha(db, trabalho.id) is None
    finally:
        await client.delete(f"{API}/admin/listas/orientadores/{orientador_id}", headers=auth_headers)
