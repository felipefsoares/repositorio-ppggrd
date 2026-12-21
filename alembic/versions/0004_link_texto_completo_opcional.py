"""link do texto completo opcional

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-22 10:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column("trabalhos", "link_texto_completo", existing_type=sa.Text(), nullable=True)


def downgrade() -> None:
    # Trabalhos sem link não cabem na coluna obrigatória: recebem um valor provisório.
    op.execute("UPDATE trabalhos SET link_texto_completo = 'https://exemplo.invalid' WHERE link_texto_completo IS NULL")
    op.alter_column("trabalhos", "link_texto_completo", existing_type=sa.Text(), nullable=False)
