from __future__ import annotations

from datetime import date, datetime
from enum import StrEnum
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import (
    ARRAY,
    CHAR,
    BigInteger,
    CheckConstraint,
    Computed,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    SmallInteger,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.shared.base_model import Base, UUIDPk

if TYPE_CHECKING:
    from app.modules.classificacoes.models import TipoProduto
    from app.modules.trabalhos.models import Trabalho


class FinalidadeArquivo(StrEnum):
    programa_executavel = "programa_executavel"
    documento_pdf = "documento_pdf"
    outro = "outro"
    imagem = "imagem"


class Arquivo(Base, UUIDPk):
    """Metadados do arquivo enviado; o conteúdo fica no volume, com o id como nome."""

    __tablename__ = "arquivos"
    __table_args__ = (CheckConstraint("tamanho_bytes > 0", name="tamanho_positivo"),)

    finalidade: Mapped[FinalidadeArquivo] = mapped_column(Enum(FinalidadeArquivo, name="finalidade_arquivo"))
    nome_original: Mapped[str] = mapped_column(String(255))
    formato: Mapped[str] = mapped_column(String(20))
    tipo_mime: Mapped[str] = mapped_column(String(100))
    tamanho_bytes: Mapped[int] = mapped_column(BigInteger)
    sha256: Mapped[str] = mapped_column(CHAR(64))
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Produto(Base, UUIDPk):
    __tablename__ = "produtos"
    __table_args__ = (
        CheckConstraint("link IS NOT NULL OR arquivo_id IS NOT NULL", name="link_ou_arquivo"),
        CheckConstraint("link IS NULL OR link LIKE 'https://%'", name="link_https"),
        Index("ix_produtos_busca", "busca", postgresql_using="gin"),
    )

    trabalho_id: Mapped[UUID] = mapped_column(ForeignKey("trabalhos.id", ondelete="CASCADE"), index=True)
    tipo_produto_id: Mapped[UUID] = mapped_column(ForeignKey("tipos_produto.id", ondelete="RESTRICT"), index=True)
    nome: Mapped[str] = mapped_column(String(200))
    descricao: Mapped[str] = mapped_column(Text)
    link: Mapped[str | None] = mapped_column(Text)
    arquivo_id: Mapped[UUID | None] = mapped_column(ForeignKey("arquivos.id", ondelete="RESTRICT"), unique=True)
    plataforma: Mapped[str | None] = mapped_column(String(200))
    versao: Mapped[str | None] = mapped_column(String(200))
    licenca: Mapped[str | None] = mapped_column(String(200))
    data: Mapped[date | None] = mapped_column(Date)
    instrucoes: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list, server_default=text("'{}'"))
    ordem: Mapped[int] = mapped_column(SmallInteger, default=0, server_default=text("0"))
    busca: Mapped[str] = mapped_column(
        TSVECTOR,
        Computed(
            "setweight(to_tsvector('portuguese', normalizar_busca(nome)), 'A') || "
            "setweight(to_tsvector('portuguese', normalizar_busca(descricao)), 'B')",
            persisted=True,
        ),
        deferred=True,
    )

    trabalho: Mapped[Trabalho] = relationship(back_populates="produtos", lazy="raise")
    tipo_produto: Mapped[TipoProduto] = relationship(lazy="raise")
    arquivo: Mapped[Arquivo | None] = relationship(lazy="raise")
    imagens: Mapped[list[ProdutoImagem]] = relationship(
        back_populates="produto",
        order_by="ProdutoImagem.ordem",
        cascade="all, delete-orphan",
        passive_deletes=True,
        lazy="raise",
    )


class ProdutoImagem(Base, UUIDPk):
    __tablename__ = "produto_imagens"

    produto_id: Mapped[UUID] = mapped_column(ForeignKey("produtos.id", ondelete="CASCADE"), index=True)
    arquivo_id: Mapped[UUID] = mapped_column(ForeignKey("arquivos.id", ondelete="RESTRICT"), unique=True)
    texto_alternativo: Mapped[str] = mapped_column(String(300))
    ordem: Mapped[int] = mapped_column(SmallInteger, default=0, server_default=text("0"))

    produto: Mapped[Produto] = relationship(back_populates="imagens", lazy="raise")
    arquivo: Mapped[Arquivo] = relationship(lazy="raise")
