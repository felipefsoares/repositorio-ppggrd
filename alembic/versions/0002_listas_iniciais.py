"""listas iniciais

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-20
"""

from collections.abc import Sequence
from decimal import Decimal

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_natureza = postgresql.ENUM("dissertacao", "outro", name="natureza_producao", create_type=False)
_regra = postgresql.ENUM(
    "sistema_web",
    "aplicativo_movel",
    "programa_executavel",
    "documento_pdf",
    "outro",
    name="regra_produto",
    create_type=False,
)

tipos_producao = sa.table("tipos_producao", sa.column("nome", sa.String), sa.column("natureza", _natureza))
tematicas = sa.table("tematicas", sa.column("nome", sa.String))
linhas_pesquisa = sa.table("linhas_pesquisa", sa.column("nome", sa.String))
tipos_produto = sa.table("tipos_produto", sa.column("nome", sa.String), sa.column("regra", _regra))
locais_estudo = sa.table(
    "locais_estudo",
    sa.column("nome", sa.String),
    sa.column("latitude", sa.Numeric(9, 6)),
    sa.column("longitude", sa.Numeric(9, 6)),
)

TIPOS_PRODUCAO = [
    ("Dissertação", "dissertacao"),
    ("Artigo", "outro"),
    ("Produto técnico/tecnológico", "outro"),
    ("Capítulo de livro", "outro"),
    ("Trabalho em evento", "outro"),
]

TEMATICAS = [
    "Inundações e cheias",
    "Erosão e terras caídas",
    "Secas e estiagens",
    "Incêndios florestais e queimadas",
    "Barragens e riscos tecnológicos",
    "Vulnerabilidade e percepção de risco",
    "Alerta e monitoramento",
    "Políticas públicas e Defesa Civil",
]

LINHAS_PESQUISA = [
    "Ameaças Naturais no Ambiente Amazônico",
    "Vulnerabilidade de Populações em Áreas de Risco",
]

TIPOS_PRODUTO = [
    ("Sistema web", "sistema_web"),
    ("Aplicativo móvel", "aplicativo_movel"),
    ("Programa executável", "programa_executavel"),
    ("Documento PDF", "documento_pdf"),
    ("Outro arquivo ou link", "outro"),
]

LOCAIS_ESTUDO = [
    ("Belém (PA)", "-1.4558", "-48.4902"),
    ("Barcarena (PA)", "-1.5058", "-48.6258"),
    ("Abaetetuba (PA)", "-1.7218", "-48.8788"),
    ("Breves (PA)", "-1.6822", "-50.4791"),
    ("Marabá (PA)", "-5.3686", "-49.1178"),
    ("Altamira (PA)", "-3.2033", "-52.2064"),
    ("Santarém (PA)", "-2.4385", "-54.6996"),
    ("Oriximiná (PA)", "-1.7656", "-55.8661"),
]


def upgrade() -> None:
    op.bulk_insert(tipos_producao, [{"nome": nome, "natureza": natureza} for nome, natureza in TIPOS_PRODUCAO])
    op.bulk_insert(tematicas, [{"nome": nome} for nome in TEMATICAS])
    op.bulk_insert(linhas_pesquisa, [{"nome": nome} for nome in LINHAS_PESQUISA])
    op.bulk_insert(tipos_produto, [{"nome": nome, "regra": regra} for nome, regra in TIPOS_PRODUTO])
    op.bulk_insert(
        locais_estudo,
        [{"nome": nome, "latitude": Decimal(lat), "longitude": Decimal(lon)} for nome, lat, lon in LOCAIS_ESTUDO],
    )
    # Orientadores: nenhum. O Programa fornece os nomes, incluídos pela área restrita.


def downgrade() -> None:
    op.execute(locais_estudo.delete().where(locais_estudo.c.nome.in_([nome for nome, _, _ in LOCAIS_ESTUDO])))
    op.execute(tipos_produto.delete().where(tipos_produto.c.nome.in_([nome for nome, _ in TIPOS_PRODUTO])))
    op.execute(linhas_pesquisa.delete().where(linhas_pesquisa.c.nome.in_(LINHAS_PESQUISA)))
    op.execute(tematicas.delete().where(tematicas.c.nome.in_(TEMATICAS)))
    op.execute(tipos_producao.delete().where(tipos_producao.c.nome.in_([nome for nome, _ in TIPOS_PRODUCAO])))
