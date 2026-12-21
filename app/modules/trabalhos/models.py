from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import (
    ARRAY,
    CheckConstraint,
    Column,
    Computed,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    SmallInteger,
    String,
    Table,
    Text,
    func,
    true,
)
from sqlalchemy.dialects.postgresql import TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.shared.base_model import Base, UUIDPk

if TYPE_CHECKING:
    from app.modules.classificacoes.models import LinhaPesquisa, LocalEstudo, Orientador, Tematica, TipoProducao
    from app.modules.produtos.models import Arquivo, Produto

# Temáticas secundárias do trabalho. A principal fica em trabalhos.tematica_principal_id e não entra aqui.
trabalho_tematicas = Table(
    "trabalho_tematicas",
    Base.metadata,
    Column("trabalho_id", ForeignKey("trabalhos.id", ondelete="CASCADE"), primary_key=True),
    Column("tematica_id", ForeignKey("tematicas.id", ondelete="RESTRICT"), primary_key=True, index=True),
)

# Pesos: A título, B palavras-chave, C autoria, D resumo.
_BUSCA_TRABALHO = (
    "setweight(to_tsvector('portuguese', normalizar_busca(titulo)), 'A') || "
    "setweight(to_tsvector('portuguese', normalizar_busca(palavras_chave)), 'B') || "
    "setweight(to_tsvector('portuguese', normalizar_busca(autores)), 'C') || "
    "setweight(to_tsvector('portuguese', normalizar_busca(resumo)), 'D')"
)


class Trabalho(Base, UUIDPk):
    __tablename__ = "trabalhos"
    __table_args__ = (
        CheckConstraint("ano >= 2016", name="ano_minimo"),
        CheckConstraint("cardinality(autores) >= 1", name="autores_minimo"),
        CheckConstraint("cardinality(palavras_chave) BETWEEN 3 AND 6", name="palavras_chave_quantidade"),
        CheckConstraint("(latitude IS NULL) = (longitude IS NULL)", name="coordenadas_em_par"),
        CheckConstraint("latitude BETWEEN -90 AND 90", name="latitude_faixa"),
        CheckConstraint("longitude BETWEEN -180 AND 180", name="longitude_faixa"),
        CheckConstraint("coorientador_id IS NULL OR coorientador_id <> orientador_id", name="coorientacao_diferente"),
        CheckConstraint("link_texto_completo LIKE 'https://%'", name="link_https"),
        Index("ix_trabalhos_busca", "busca", postgresql_using="gin"),
    )

    titulo: Mapped[str] = mapped_column(String(500))
    autores: Mapped[list[str]] = mapped_column(ARRAY(Text))
    ano: Mapped[int] = mapped_column(SmallInteger)
    palavras_chave: Mapped[list[str]] = mapped_column(ARRAY(Text))
    resumo: Mapped[str] = mapped_column(Text)
    link_texto_completo: Mapped[str | None] = mapped_column(Text)
    # PDF do trabalho. Opcional só no banco, por causa de trabalhos anteriores a este campo; a API o exige.
    arquivo_id: Mapped[UUID | None] = mapped_column(ForeignKey("arquivos.id", ondelete="RESTRICT"), unique=True)

    tipo_producao_id: Mapped[UUID] = mapped_column(ForeignKey("tipos_producao.id", ondelete="RESTRICT"), index=True)
    linha_pesquisa_id: Mapped[UUID] = mapped_column(ForeignKey("linhas_pesquisa.id", ondelete="RESTRICT"), index=True)
    local_id: Mapped[UUID] = mapped_column(ForeignKey("locais_estudo.id", ondelete="RESTRICT"), index=True)
    orientador_id: Mapped[UUID] = mapped_column(ForeignKey("orientadores.id", ondelete="RESTRICT"), index=True)
    coorientador_id: Mapped[UUID | None] = mapped_column(ForeignKey("orientadores.id", ondelete="RESTRICT"), index=True)
    tematica_principal_id: Mapped[UUID] = mapped_column(ForeignKey("tematicas.id", ondelete="RESTRICT"), index=True)

    latitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    longitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))

    problema: Mapped[str | None] = mapped_column(Text)
    objetivos: Mapped[str | None] = mapped_column(Text)
    resultados: Mapped[str | None] = mapped_column(Text)
    relevancia: Mapped[str | None] = mapped_column(Text)

    visivel: Mapped[bool] = mapped_column(default=True, server_default=true())
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    atualizado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    busca: Mapped[str] = mapped_column(TSVECTOR, Computed(_BUSCA_TRABALHO, persisted=True), deferred=True)

    arquivo: Mapped[Arquivo | None] = relationship(lazy="raise")
    tipo_producao: Mapped[TipoProducao] = relationship(lazy="raise")
    linha_pesquisa: Mapped[LinhaPesquisa] = relationship(lazy="raise")
    local: Mapped[LocalEstudo] = relationship(lazy="raise")
    orientador: Mapped[Orientador] = relationship(foreign_keys=[orientador_id], lazy="raise")
    coorientador: Mapped[Orientador | None] = relationship(foreign_keys=[coorientador_id], lazy="raise")
    tematica_principal: Mapped[Tematica] = relationship(foreign_keys=[tematica_principal_id], lazy="raise")
    tematicas_secundarias: Mapped[list[Tematica]] = relationship(secondary=trabalho_tematicas, lazy="raise")
    produtos: Mapped[list[Produto]] = relationship(
        back_populates="trabalho",
        order_by="Produto.ordem",
        cascade="all, delete-orphan",
        passive_deletes=True,
        lazy="raise",
    )
