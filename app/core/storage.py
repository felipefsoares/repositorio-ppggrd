"""Arquivos enviados, guardados no volume com o UUID como nome (R8)."""

import hashlib
from pathlib import Path
from typing import BinaryIO
from uuid import UUID

import anyio.to_thread

from app.core.config import get_settings
from app.core.exceptions import ArquivoMuitoGrandeError

_BLOCO = 1024 * 1024
_BYTES_INICIAIS = 16


def caminho(arquivo_id: UUID) -> Path:
    return get_settings().arquivos_dir / str(arquivo_id)


def _gravar(destino: Path, fluxo: BinaryIO, limite_bytes: int) -> tuple[int, str, bytes]:
    destino.parent.mkdir(parents=True, exist_ok=True)
    resumo = hashlib.sha256()
    tamanho = 0
    inicio = b""
    try:
        with destino.open("wb") as saida:
            while bloco := fluxo.read(_BLOCO):
                if not inicio:
                    inicio = bloco[:_BYTES_INICIAIS]
                tamanho += len(bloco)
                if tamanho > limite_bytes:
                    raise ArquivoMuitoGrandeError(limite_bytes)
                resumo.update(bloco)
                saida.write(bloco)
    except BaseException:
        destino.unlink(missing_ok=True)
        raise
    return tamanho, resumo.hexdigest(), inicio


async def gravar(arquivo_id: UUID, fluxo: BinaryIO, limite_bytes: int) -> tuple[int, str, bytes]:
    """Copia em blocos, fora do event loop. Passou do limite: apaga o que gravou e lança o erro."""
    return await anyio.to_thread.run_sync(_gravar, caminho(arquivo_id), fluxo, limite_bytes)


def _remover(ids: list[UUID]) -> None:
    for arquivo_id in ids:
        caminho(arquivo_id).unlink(missing_ok=True)


async def remover(ids: list[UUID]) -> None:
    await anyio.to_thread.run_sync(_remover, ids)


def _listar() -> dict[UUID, float]:
    pasta = get_settings().arquivos_dir
    if not pasta.is_dir():
        return {}
    encontrados: dict[UUID, float] = {}
    for item in pasta.iterdir():
        try:
            encontrados[UUID(item.name)] = item.stat().st_mtime
        except (ValueError, OSError):
            continue  # nome que não é UUID não é nosso
    return encontrados


async def listar() -> dict[UUID, float]:
    """Arquivos no disco e a data de modificação de cada um (segundos desde 1970)."""
    return await anyio.to_thread.run_sync(_listar)
