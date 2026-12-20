from datetime import datetime
from enum import StrEnum

from sqlalchemy import CheckConstraint, DateTime, Enum, String, Text, func, true
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.base_model import Base, UUIDPk


class PerfilConta(StrEnum):
    administrador = "administrador"
    equipe = "equipe"


class Conta(Base, UUIDPk):
    __tablename__ = "contas"
    __table_args__ = (CheckConstraint("email = lower(email)", name="email_minusculo"),)

    nome: Mapped[str] = mapped_column(String(150))
    email: Mapped[str] = mapped_column(String(254), unique=True)
    senha_hash: Mapped[str] = mapped_column(Text)
    perfil: Mapped[PerfilConta] = mapped_column(Enum(PerfilConta, name="perfil_conta"))
    ativa: Mapped[bool] = mapped_column(default=True, server_default=true())
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
