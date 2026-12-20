import re
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import Field, field_validator

from app.modules.contas.models import PerfilConta
from app.shared.base_schema import SchemaBase

SENHA_MINIMA = 12
_PADRAO_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class TokenCreate(SchemaBase):
    email: str = Field(min_length=1, max_length=254, description="E-mail da conta.")
    senha: str = Field(min_length=1, max_length=256, description="Senha da conta.")

    @field_validator("email")
    @classmethod
    def _minusculas(cls, valor: str) -> str:
        return valor.lower()


class TokenResponse(SchemaBase):
    access_token: str
    token_type: Literal["bearer"] = "bearer"  # noqa: S105 -- nome do esquema OAuth2, não é senha
    expira_em: datetime


class ContaCreate(SchemaBase):
    """Usado pelo comando `criar-conta`; a API não oferece autocadastro."""

    nome: str = Field(min_length=1, max_length=150)
    email: str = Field(min_length=3, max_length=254)
    perfil: PerfilConta
    senha: str = Field(min_length=SENHA_MINIMA, max_length=256)

    @field_validator("email")
    @classmethod
    def _email_valido(cls, valor: str) -> str:
        if not _PADRAO_EMAIL.match(valor):
            raise ValueError("Informe um e-mail válido.")
        return valor.lower()


class ContaResponse(SchemaBase):
    id: UUID
    nome: str
    email: str
    perfil: PerfilConta
    ativa: bool
    permissoes: list[str]
