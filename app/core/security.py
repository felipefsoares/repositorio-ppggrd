import asyncio
from datetime import UTC, datetime, timedelta
from uuid import UUID

import jwt
from pwdlib import PasswordHash

from app.core.config import get_settings
from app.core.exceptions import NaoAutenticadoError

_ALGORITMO = "HS256"
_hasher = PasswordHash.recommended()

# Conferida quando o e-mail não existe, para que o tempo de resposta não revele quais contas existem.
HASH_FICTICIO: str = _hasher.hash("senha-ficticia-para-igualar-o-tempo-de-resposta")


def hash_senha(senha: str) -> str:
    return _hasher.hash(senha)


def verificar_senha(senha: str, hash_armazenado: str) -> bool:
    return _hasher.verify(senha, hash_armazenado)


async def hash_senha_async(senha: str) -> str:
    """O cálculo do Argon2 é pesado: roda fora do event loop."""
    return await asyncio.to_thread(hash_senha, senha)


async def verificar_senha_async(senha: str, hash_armazenado: str) -> bool:
    return await asyncio.to_thread(verificar_senha, senha, hash_armazenado)


def criar_token(conta_id: UUID) -> tuple[str, datetime]:
    """Devolve o JWT e o instante em que ele expira."""
    settings = get_settings()
    agora = datetime.now(UTC)
    expira_em = agora + timedelta(minutes=settings.jwt_expira_minutos)
    carga = {"sub": str(conta_id), "iat": agora, "exp": expira_em}
    token = jwt.encode(carga, settings.jwt_secret.get_secret_value(), algorithm=_ALGORITMO)
    return token, expira_em


def ler_token(token: str) -> UUID:
    """Valida o JWT e devolve o id da conta. Token inválido ou expirado lança NaoAutenticadoError."""
    try:
        carga = jwt.decode(
            token,
            get_settings().jwt_secret.get_secret_value(),
            algorithms=[_ALGORITMO],
            options={"require": ["exp", "sub"]},
        )
        return UUID(str(carga["sub"]))
    except (jwt.PyJWTError, ValueError, KeyError) as erro:
        raise NaoAutenticadoError("Token inválido ou expirado.") from erro
