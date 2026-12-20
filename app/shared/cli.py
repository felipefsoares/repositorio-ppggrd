"""Comandos de contas, executados pelo responsável técnico (contracts/cli.md).

    docker compose exec api python -m app.shared.cli <comando> [argumentos]
"""

import argparse
import asyncio
import getpass
import sys
from collections.abc import Awaitable, Callable, Sequence

from pydantic import ValidationError

from app.core.database import SessionLocal
from app.core.exceptions import DominioError, ErroCampo, ValidacaoError
from app.modules.contas.models import PerfilConta
from app.modules.contas.schemas import SENHA_MINIMA, ContaCreate
from app.modules.contas.service import ContaService

Comando = Callable[[argparse.Namespace, ContaService], Awaitable[str]]


def _falhar(mensagem: str) -> None:
    print(mensagem, file=sys.stderr)
    raise SystemExit(1)


def _pedir_senha() -> str:
    """A senha nunca é aceita como argumento, para não ficar no histórico do terminal."""
    senha = getpass.getpass("Senha: ")
    if len(senha) < SENHA_MINIMA:
        _falhar(f"A senha deve ter ao menos {SENHA_MINIMA} caracteres.")
    if senha != getpass.getpass("Repita a senha: "):
        _falhar("As senhas informadas são diferentes.")
    return senha


async def _criar_conta(args: argparse.Namespace, service: ContaService) -> str:
    dados = ContaCreate(nome=args.nome, email=args.email, perfil=args.perfil, senha=args.senha)
    conta = await service.criar(dados)
    return f"Conta criada: {conta.email} ({conta.perfil.value})."


async def _ativar_conta(args: argparse.Namespace, service: ContaService) -> str:
    conta = await service.ativar(args.email)
    return f"Conta ativada: {conta.email}."


async def _desativar_conta(args: argparse.Namespace, service: ContaService) -> str:
    conta = await service.desativar(args.email)
    return f"Conta desativada: {conta.email}."


async def _alterar_perfil(args: argparse.Namespace, service: ContaService) -> str:
    conta = await service.alterar_perfil(args.email, args.perfil)
    return f"Perfil de {conta.email} alterado para {conta.perfil.value}."


async def _redefinir_senha(args: argparse.Namespace, service: ContaService) -> str:
    conta = await service.redefinir_senha(args.email, args.senha)
    return f"Senha redefinida: {conta.email}."


COMANDOS: dict[str, Comando] = {
    "criar-conta": _criar_conta,
    "ativar-conta": _ativar_conta,
    "desativar-conta": _desativar_conta,
    "alterar-perfil": _alterar_perfil,
    "redefinir-senha": _redefinir_senha,
}

_PERFIS = [perfil.value for perfil in PerfilConta]


def _montar_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m app.shared.cli", description="Gestão de contas da área restrita.")
    subcomandos = parser.add_subparsers(dest="comando", required=True)

    criar = subcomandos.add_parser("criar-conta", help="Cria uma conta ativa.")
    criar.add_argument("--nome", required=True)
    criar.add_argument("--email", required=True)
    criar.add_argument("--perfil", required=True, choices=_PERFIS, type=PerfilConta)

    for nome, ajuda in (
        ("ativar-conta", "Libera o acesso."),
        ("desativar-conta", "Recusa o acesso imediatamente, mesmo com token válido."),
        ("redefinir-senha", "Troca a senha."),
    ):
        subcomandos.add_parser(nome, help=ajuda).add_argument("--email", required=True)

    alterar = subcomandos.add_parser("alterar-perfil", help="Muda o perfil.")
    alterar.add_argument("--email", required=True)
    alterar.add_argument("--perfil", required=True, choices=_PERFIS, type=PerfilConta)
    return parser


async def _executar(args: argparse.Namespace) -> str:
    async with SessionLocal() as session:
        return await COMANDOS[args.comando](args, ContaService(session))


def _descrever(erros: Sequence[ErroCampo]) -> str:
    return "; ".join(f"{erro.campo}: {erro.mensagem}" for erro in erros)


def main(argv: Sequence[str] | None = None) -> int:
    args = _montar_parser().parse_args(argv)
    if args.comando in {"criar-conta", "redefinir-senha"}:
        args.senha = _pedir_senha()
    try:
        print(asyncio.run(_executar(args)))
    except ValidationError as erro:
        _falhar("; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in erro.errors()))
    except ValidacaoError as erro:
        _falhar(_descrever(erro.erros))
    except DominioError as erro:
        _falhar(erro.detalhe)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
