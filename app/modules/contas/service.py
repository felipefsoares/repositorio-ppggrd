from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflitoError, ErroCampo, NaoAutenticadoError, NaoEncontradoError, ValidacaoError
from app.core.security import (
    HASH_FICTICIO,
    criar_token,
    hash_senha_async,
    ler_token,
    verificar_senha_async,
)
from app.modules.contas.models import Conta, PerfilConta
from app.modules.contas.repository import ContaRepository
from app.modules.contas.schemas import SENHA_MINIMA, ContaCreate, ContaResponse, TokenCreate, TokenResponse

MENSAGEM_LOGIN_RECUSADO = "E-mail ou senha incorretos."

# Nesta versão os dois perfis têm as mesmas permissões (FR-051).
PERMISSOES_AREA_RESTRITA = ["trabalhos:gerenciar", "listas:gerenciar", "arquivos:enviar"]


class ContaService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repository = ContaRepository(session)

    async def autenticar(self, dados: TokenCreate) -> TokenResponse:
        """Resposta única para e-mail inexistente, senha errada e conta inativa."""
        conta = await self.repository.obter_por_email(dados.email)
        hash_armazenado = conta.senha_hash if conta else HASH_FICTICIO
        senha_confere = await verificar_senha_async(dados.senha, hash_armazenado)
        if conta is None or not senha_confere or not conta.ativa:
            raise NaoAutenticadoError(MENSAGEM_LOGIN_RECUSADO)
        token, expira_em = criar_token(conta.id)
        return TokenResponse(access_token=token, expira_em=expira_em)

    async def obter_conta_ativa(self, token: str) -> Conta:
        """Relê a conta a cada operação: desativá-la vale de imediato, mesmo com token válido."""
        conta = await self.repository.obter_por_id(ler_token(token))
        if conta is None or not conta.ativa:
            raise NaoAutenticadoError("Conta inexistente ou inativa.")
        return conta

    def detalhar(self, conta: Conta) -> ContaResponse:
        return ContaResponse(
            id=conta.id,
            nome=conta.nome,
            email=conta.email,
            perfil=conta.perfil,
            ativa=conta.ativa,
            permissoes=list(PERMISSOES_AREA_RESTRITA),
        )

    async def criar(self, dados: ContaCreate) -> Conta:
        if await self.repository.obter_por_email(dados.email) is not None:
            raise ConflitoError("Já existe uma conta com este e-mail.")
        conta = Conta(
            nome=dados.nome,
            email=dados.email,
            senha_hash=await hash_senha_async(dados.senha),
            perfil=dados.perfil,
            ativa=True,
        )
        try:
            await self.repository.incluir(conta)
        except IntegrityError as erro:
            raise ConflitoError("Já existe uma conta com este e-mail.") from erro
        await self.session.commit()
        return conta

    async def ativar(self, email: str) -> Conta:
        return await self._alterar_situacao(email, ativa=True)

    async def desativar(self, email: str) -> Conta:
        return await self._alterar_situacao(email, ativa=False)

    async def alterar_perfil(self, email: str, perfil: PerfilConta) -> Conta:
        conta = await self._obter_por_email(email)
        conta.perfil = perfil
        await self.session.commit()
        return conta

    async def redefinir_senha(self, email: str, senha: str) -> Conta:
        if len(senha) < SENHA_MINIMA:
            raise ValidacaoError([ErroCampo("senha", f"A senha deve ter ao menos {SENHA_MINIMA} caracteres.")])
        conta = await self._obter_por_email(email)
        conta.senha_hash = await hash_senha_async(senha)
        await self.session.commit()
        return conta

    async def _alterar_situacao(self, email: str, *, ativa: bool) -> Conta:
        conta = await self._obter_por_email(email)
        conta.ativa = ativa
        await self.session.commit()
        return conta

    async def _obter_por_email(self, email: str) -> Conta:
        conta = await self.repository.obter_por_email(email)
        if conta is None:
            raise NaoEncontradoError("Conta não encontrada.")
        return conta
