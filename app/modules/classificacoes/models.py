from decimal import Decimal
from enum import StrEnum

from sqlalchemy import CheckConstraint, Computed, Enum, Index, Numeric, String, text
from sqlalchemy.dialects.postgresql import TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.base_model import Base, UUIDPk

COLLATION = "pt-BR-x-icu"


class NaturezaProducao(StrEnum):
    """Comportamento interno do tipo de produção; não é alterável pela API."""

    dissertacao = "dissertacao"
    outro = "outro"


class RegraProduto(StrEnum):
    """Regra de validação do tipo de produto; não é alterável pela API."""

    sistema_web = "sistema_web"
    aplicativo_movel = "aplicativo_movel"
    programa_executavel = "programa_executavel"
    documento_pdf = "documento_pdf"
    outro = "outro"


def _restricoes_nome(tabela: str) -> tuple[CheckConstraint, Index]:
    """Nome não vazio e único sem diferenciar maiúsculas (collation ICU pt-BR)."""
    return (
        CheckConstraint("length(btrim(nome)) > 0", name="nome_nao_vazio"),
        Index(f"uq_{tabela}_nome_lower", text(f'lower(nome COLLATE "{COLLATION}")'), unique=True),
    )


def _coluna_busca() -> Mapped[str]:
    """Vetor de busca gerado pelo banco a partir do nome."""
    return mapped_column(
        TSVECTOR,
        Computed("to_tsvector('portuguese', normalizar_busca(nome))", persisted=True),
        deferred=True,
    )


class ItemLista(Base, UUIDPk):
    """Base comum das seis listas gerenciadas: id e nome."""

    __abstract__ = True

    nome: Mapped[str] = mapped_column(String(200))


class TipoProducao(ItemLista):
    __tablename__ = "tipos_producao"
    __table_args__ = _restricoes_nome("tipos_producao")

    natureza: Mapped[NaturezaProducao] = mapped_column(
        Enum(NaturezaProducao, name="natureza_producao"),
        default=NaturezaProducao.outro,
        server_default=NaturezaProducao.outro.value,
    )


class Tematica(ItemLista):
    __tablename__ = "tematicas"
    __table_args__ = _restricoes_nome("tematicas")

    busca: Mapped[str] = _coluna_busca()


class LinhaPesquisa(ItemLista):
    __tablename__ = "linhas_pesquisa"
    __table_args__ = _restricoes_nome("linhas_pesquisa")


class LocalEstudo(ItemLista):
    __tablename__ = "locais_estudo"
    __table_args__ = (
        *_restricoes_nome("locais_estudo"),
        CheckConstraint("(latitude IS NULL) = (longitude IS NULL)", name="coordenadas_em_par"),
        CheckConstraint("latitude BETWEEN -90 AND 90", name="latitude_faixa"),
        CheckConstraint("longitude BETWEEN -180 AND 180", name="longitude_faixa"),
    )

    latitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    longitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    busca: Mapped[str] = _coluna_busca()


class TipoProduto(ItemLista):
    __tablename__ = "tipos_produto"
    __table_args__ = _restricoes_nome("tipos_produto")

    regra: Mapped[RegraProduto] = mapped_column(
        Enum(RegraProduto, name="regra_produto"),
        default=RegraProduto.outro,
        server_default=RegraProduto.outro.value,
    )


class Orientador(ItemLista):
    __tablename__ = "orientadores"
    __table_args__ = _restricoes_nome("orientadores")

    busca: Mapped[str] = _coluna_busca()
