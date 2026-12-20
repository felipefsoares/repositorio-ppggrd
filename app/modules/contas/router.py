from fastapi import APIRouter

from app.core.exceptions import respostas_erro
from app.modules.contas.schemas import ContaResponse, TokenCreate, TokenResponse
from app.modules.contas.service import ContaService
from app.shared.dependencies import ContaAtualDep, SessionDep

router = APIRouter(prefix="/auth", tags=["Autenticação"])


@router.post(
    "/login",
    response_model=TokenResponse,
    summary="Entrar",
    description=(
        "Troca e-mail e senha por um token JWT. Endpoint público. "
        "A recusa tem sempre a mesma mensagem: e-mail errado, senha errada ou conta inativa."
    ),
    responses=respostas_erro(401, 422),
)
async def entrar(dados: TokenCreate, session: SessionDep) -> TokenResponse:
    return await ContaService(session).autenticar(dados)


@router.get(
    "/me",
    response_model=ContaResponse,
    summary="Dados da própria conta",
    description="Nome, e-mail, perfil e permissões da conta autenticada.",
    responses=respostas_erro(401),
)
async def minha_conta(conta: ContaAtualDep, session: SessionDep) -> ContaResponse:
    return ContaService(session).detalhar(conta)
