from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_session
from app.core.exceptions import NaoAutenticadoError
from app.modules.contas.models import Conta
from app.modules.contas.service import ContaService

# scope="function" fecha a sessão antes do envio da resposta, para que downloads longos não prendam conexões.
SessionDep = Annotated[AsyncSession, Depends(get_session, scope="function")]

_esquema_bearer = HTTPBearer(auto_error=False, description="Token JWT obtido em POST /auth/login.")


async def obter_conta_atual(
    session: SessionDep,
    credenciais: Annotated[HTTPAuthorizationCredentials | None, Depends(_esquema_bearer)],
) -> Conta:
    """Valida o token, relê a conta e recusa contas inativas."""
    if credenciais is None:
        raise NaoAutenticadoError()
    return await ContaService(session).obter_conta_ativa(credenciais.credentials)


ContaAtualDep = Annotated[Conta, Depends(obter_conta_atual)]
