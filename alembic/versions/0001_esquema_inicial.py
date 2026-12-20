"""esquema inicial

Revision ID: 0001
Revises:
Create Date: 2026-12-20 15:54:14.195827
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS unaccent")
    # Normalização da busca: minúsculas, sem acentos e plural "-ões" tratado como "-ão" (R2).
    op.execute(
        """
        CREATE FUNCTION normalizar_busca(texto text) RETURNS text
        LANGUAGE sql IMMUTABLE PARALLEL SAFE STRICT
        AS $$
            SELECT regexp_replace(lower(public.unaccent('public.unaccent', texto)), 'oes\\M', 'ao', 'g')
        $$
        """
    )
    op.execute(
        """
        CREATE FUNCTION normalizar_busca(texto text[]) RETURNS text
        LANGUAGE sql IMMUTABLE PARALLEL SAFE STRICT
        AS $$
            SELECT normalizar_busca(array_to_string(texto, ' '))
        $$
        """
    )
    op.create_table(
        "arquivos",
        sa.Column(
            "finalidade",
            sa.Enum("programa_executavel", "documento_pdf", "outro", "imagem", name="finalidade_arquivo"),
            nullable=False,
        ),
        sa.Column("nome_original", sa.String(length=255), nullable=False),
        sa.Column("formato", sa.String(length=20), nullable=False),
        sa.Column("tipo_mime", sa.String(length=100), nullable=False),
        sa.Column("tamanho_bytes", sa.BigInteger(), nullable=False),
        sa.Column("sha256", sa.CHAR(length=64), nullable=False),
        sa.Column("criado_em", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.CheckConstraint("tamanho_bytes > 0", name=op.f("ck_arquivos_tamanho_positivo")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_arquivos")),
    )
    op.create_table(
        "contas",
        sa.Column("nome", sa.String(length=150), nullable=False),
        sa.Column("email", sa.String(length=254), nullable=False),
        sa.Column("senha_hash", sa.Text(), nullable=False),
        sa.Column("perfil", sa.Enum("administrador", "equipe", name="perfil_conta"), nullable=False),
        sa.Column("ativa", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("criado_em", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.CheckConstraint("email = lower(email)", name=op.f("ck_contas_email_minusculo")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_contas")),
        sa.UniqueConstraint("email", name=op.f("uq_contas_email")),
    )
    op.create_table(
        "linhas_pesquisa",
        sa.Column("nome", sa.String(length=200), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.CheckConstraint("length(btrim(nome)) > 0", name=op.f("ck_linhas_pesquisa_nome_nao_vazio")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_linhas_pesquisa")),
    )
    op.create_index(
        "uq_linhas_pesquisa_nome_lower",
        "linhas_pesquisa",
        [sa.literal_column('lower(nome COLLATE "pt-BR-x-icu")')],
        unique=True,
    )
    op.create_table(
        "locais_estudo",
        sa.Column("latitude", sa.Numeric(precision=9, scale=6), nullable=True),
        sa.Column("longitude", sa.Numeric(precision=9, scale=6), nullable=True),
        sa.Column(
            "busca",
            postgresql.TSVECTOR(),
            sa.Computed("to_tsvector('portuguese', normalizar_busca(nome))", persisted=True),
            nullable=False,
        ),
        sa.Column("nome", sa.String(length=200), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.CheckConstraint(
            "(latitude IS NULL) = (longitude IS NULL)", name=op.f("ck_locais_estudo_coordenadas_em_par")
        ),
        sa.CheckConstraint("latitude BETWEEN -90 AND 90", name=op.f("ck_locais_estudo_latitude_faixa")),
        sa.CheckConstraint("length(btrim(nome)) > 0", name=op.f("ck_locais_estudo_nome_nao_vazio")),
        sa.CheckConstraint("longitude BETWEEN -180 AND 180", name=op.f("ck_locais_estudo_longitude_faixa")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_locais_estudo")),
    )
    op.create_index(
        "uq_locais_estudo_nome_lower",
        "locais_estudo",
        [sa.literal_column('lower(nome COLLATE "pt-BR-x-icu")')],
        unique=True,
    )
    op.create_table(
        "orientadores",
        sa.Column(
            "busca",
            postgresql.TSVECTOR(),
            sa.Computed("to_tsvector('portuguese', normalizar_busca(nome))", persisted=True),
            nullable=False,
        ),
        sa.Column("nome", sa.String(length=200), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.CheckConstraint("length(btrim(nome)) > 0", name=op.f("ck_orientadores_nome_nao_vazio")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_orientadores")),
    )
    op.create_index(
        "uq_orientadores_nome_lower",
        "orientadores",
        [sa.literal_column('lower(nome COLLATE "pt-BR-x-icu")')],
        unique=True,
    )
    op.create_table(
        "tematicas",
        sa.Column(
            "busca",
            postgresql.TSVECTOR(),
            sa.Computed("to_tsvector('portuguese', normalizar_busca(nome))", persisted=True),
            nullable=False,
        ),
        sa.Column("nome", sa.String(length=200), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.CheckConstraint("length(btrim(nome)) > 0", name=op.f("ck_tematicas_nome_nao_vazio")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_tematicas")),
    )
    op.create_index(
        "uq_tematicas_nome_lower", "tematicas", [sa.literal_column('lower(nome COLLATE "pt-BR-x-icu")')], unique=True
    )
    op.create_table(
        "tipos_producao",
        sa.Column(
            "natureza",
            sa.Enum("dissertacao", "outro", name="natureza_producao"),
            server_default="outro",
            nullable=False,
        ),
        sa.Column("nome", sa.String(length=200), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.CheckConstraint("length(btrim(nome)) > 0", name=op.f("ck_tipos_producao_nome_nao_vazio")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_tipos_producao")),
    )
    op.create_index(
        "uq_tipos_producao_nome_lower",
        "tipos_producao",
        [sa.literal_column('lower(nome COLLATE "pt-BR-x-icu")')],
        unique=True,
    )
    op.create_table(
        "tipos_produto",
        sa.Column(
            "regra",
            sa.Enum(
                "sistema_web", "aplicativo_movel", "programa_executavel", "documento_pdf", "outro", name="regra_produto"
            ),
            server_default="outro",
            nullable=False,
        ),
        sa.Column("nome", sa.String(length=200), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.CheckConstraint("length(btrim(nome)) > 0", name=op.f("ck_tipos_produto_nome_nao_vazio")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_tipos_produto")),
    )
    op.create_index(
        "uq_tipos_produto_nome_lower",
        "tipos_produto",
        [sa.literal_column('lower(nome COLLATE "pt-BR-x-icu")')],
        unique=True,
    )
    op.create_table(
        "trabalhos",
        sa.Column("titulo", sa.String(length=500), nullable=False),
        sa.Column("autores", sa.ARRAY(sa.Text()), nullable=False),
        sa.Column("ano", sa.SmallInteger(), nullable=False),
        sa.Column("palavras_chave", sa.ARRAY(sa.Text()), nullable=False),
        sa.Column("resumo", sa.Text(), nullable=False),
        sa.Column("link_texto_completo", sa.Text(), nullable=False),
        sa.Column("tipo_producao_id", sa.Uuid(), nullable=False),
        sa.Column("linha_pesquisa_id", sa.Uuid(), nullable=False),
        sa.Column("local_id", sa.Uuid(), nullable=False),
        sa.Column("orientador_id", sa.Uuid(), nullable=False),
        sa.Column("coorientador_id", sa.Uuid(), nullable=True),
        sa.Column("tematica_principal_id", sa.Uuid(), nullable=False),
        sa.Column("latitude", sa.Numeric(precision=9, scale=6), nullable=True),
        sa.Column("longitude", sa.Numeric(precision=9, scale=6), nullable=True),
        sa.Column("problema", sa.Text(), nullable=True),
        sa.Column("objetivos", sa.Text(), nullable=True),
        sa.Column("resultados", sa.Text(), nullable=True),
        sa.Column("relevancia", sa.Text(), nullable=True),
        sa.Column("visivel", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("criado_em", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("atualizado_em", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column(
            "busca",
            postgresql.TSVECTOR(),
            sa.Computed(
                "setweight(to_tsvector('portuguese', normalizar_busca(titulo)), 'A') || setweight(to_tsvector('portuguese', normalizar_busca(palavras_chave)), 'B') || setweight(to_tsvector('portuguese', normalizar_busca(autores)), 'C') || setweight(to_tsvector('portuguese', normalizar_busca(resumo)), 'D')",
                persisted=True,
            ),
            nullable=False,
        ),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.CheckConstraint("link_texto_completo LIKE 'https://%'", name=op.f("ck_trabalhos_link_https")),
        sa.CheckConstraint("(latitude IS NULL) = (longitude IS NULL)", name=op.f("ck_trabalhos_coordenadas_em_par")),
        sa.CheckConstraint("ano >= 2016", name=op.f("ck_trabalhos_ano_minimo")),
        sa.CheckConstraint("cardinality(autores) >= 1", name=op.f("ck_trabalhos_autores_minimo")),
        sa.CheckConstraint(
            "cardinality(palavras_chave) BETWEEN 3 AND 6", name=op.f("ck_trabalhos_palavras_chave_quantidade")
        ),
        sa.CheckConstraint(
            "coorientador_id IS NULL OR coorientador_id <> orientador_id",
            name=op.f("ck_trabalhos_coorientacao_diferente"),
        ),
        sa.CheckConstraint("latitude BETWEEN -90 AND 90", name=op.f("ck_trabalhos_latitude_faixa")),
        sa.CheckConstraint("longitude BETWEEN -180 AND 180", name=op.f("ck_trabalhos_longitude_faixa")),
        sa.ForeignKeyConstraint(
            ["coorientador_id"],
            ["orientadores.id"],
            name=op.f("fk_trabalhos_coorientador_id_orientadores"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["linha_pesquisa_id"],
            ["linhas_pesquisa.id"],
            name=op.f("fk_trabalhos_linha_pesquisa_id_linhas_pesquisa"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["local_id"], ["locais_estudo.id"], name=op.f("fk_trabalhos_local_id_locais_estudo"), ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["orientador_id"],
            ["orientadores.id"],
            name=op.f("fk_trabalhos_orientador_id_orientadores"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tematica_principal_id"],
            ["tematicas.id"],
            name=op.f("fk_trabalhos_tematica_principal_id_tematicas"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tipo_producao_id"],
            ["tipos_producao.id"],
            name=op.f("fk_trabalhos_tipo_producao_id_tipos_producao"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_trabalhos")),
    )
    op.create_index("ix_trabalhos_busca", "trabalhos", ["busca"], unique=False, postgresql_using="gin")
    op.create_index(op.f("ix_trabalhos_coorientador_id"), "trabalhos", ["coorientador_id"], unique=False)
    op.create_index(op.f("ix_trabalhos_linha_pesquisa_id"), "trabalhos", ["linha_pesquisa_id"], unique=False)
    op.create_index(op.f("ix_trabalhos_local_id"), "trabalhos", ["local_id"], unique=False)
    op.create_index(op.f("ix_trabalhos_orientador_id"), "trabalhos", ["orientador_id"], unique=False)
    op.create_index(op.f("ix_trabalhos_tematica_principal_id"), "trabalhos", ["tematica_principal_id"], unique=False)
    op.create_index(op.f("ix_trabalhos_tipo_producao_id"), "trabalhos", ["tipo_producao_id"], unique=False)
    op.create_table(
        "produtos",
        sa.Column("trabalho_id", sa.Uuid(), nullable=False),
        sa.Column("tipo_produto_id", sa.Uuid(), nullable=False),
        sa.Column("nome", sa.String(length=200), nullable=False),
        sa.Column("descricao", sa.Text(), nullable=False),
        sa.Column("link", sa.Text(), nullable=True),
        sa.Column("arquivo_id", sa.Uuid(), nullable=True),
        sa.Column("plataforma", sa.String(length=200), nullable=True),
        sa.Column("versao", sa.String(length=200), nullable=True),
        sa.Column("licenca", sa.String(length=200), nullable=True),
        sa.Column("data", sa.Date(), nullable=True),
        sa.Column("instrucoes", sa.ARRAY(sa.Text()), server_default=sa.text("'{}'"), nullable=False),
        sa.Column("ordem", sa.SmallInteger(), server_default=sa.text("0"), nullable=False),
        sa.Column(
            "busca",
            postgresql.TSVECTOR(),
            sa.Computed(
                "setweight(to_tsvector('portuguese', normalizar_busca(nome)), 'A') || setweight(to_tsvector('portuguese', normalizar_busca(descricao)), 'B')",
                persisted=True,
            ),
            nullable=False,
        ),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.CheckConstraint("link IS NULL OR link LIKE 'https://%'", name=op.f("ck_produtos_link_https")),
        sa.CheckConstraint("link IS NOT NULL OR arquivo_id IS NOT NULL", name=op.f("ck_produtos_link_ou_arquivo")),
        sa.ForeignKeyConstraint(
            ["arquivo_id"], ["arquivos.id"], name=op.f("fk_produtos_arquivo_id_arquivos"), ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["tipo_produto_id"],
            ["tipos_produto.id"],
            name=op.f("fk_produtos_tipo_produto_id_tipos_produto"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["trabalho_id"], ["trabalhos.id"], name=op.f("fk_produtos_trabalho_id_trabalhos"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_produtos")),
        sa.UniqueConstraint("arquivo_id", name=op.f("uq_produtos_arquivo_id")),
    )
    op.create_index("ix_produtos_busca", "produtos", ["busca"], unique=False, postgresql_using="gin")
    op.create_index(op.f("ix_produtos_tipo_produto_id"), "produtos", ["tipo_produto_id"], unique=False)
    op.create_index(op.f("ix_produtos_trabalho_id"), "produtos", ["trabalho_id"], unique=False)
    op.create_table(
        "trabalho_tematicas",
        sa.Column("trabalho_id", sa.Uuid(), nullable=False),
        sa.Column("tematica_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["tematica_id"],
            ["tematicas.id"],
            name=op.f("fk_trabalho_tematicas_tematica_id_tematicas"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["trabalho_id"],
            ["trabalhos.id"],
            name=op.f("fk_trabalho_tematicas_trabalho_id_trabalhos"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("trabalho_id", "tematica_id", name=op.f("pk_trabalho_tematicas")),
    )
    op.create_index(op.f("ix_trabalho_tematicas_tematica_id"), "trabalho_tematicas", ["tematica_id"], unique=False)
    op.create_table(
        "produto_imagens",
        sa.Column("produto_id", sa.Uuid(), nullable=False),
        sa.Column("arquivo_id", sa.Uuid(), nullable=False),
        sa.Column("texto_alternativo", sa.String(length=300), nullable=False),
        sa.Column("ordem", sa.SmallInteger(), server_default=sa.text("0"), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["arquivo_id"], ["arquivos.id"], name=op.f("fk_produto_imagens_arquivo_id_arquivos"), ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["produto_id"], ["produtos.id"], name=op.f("fk_produto_imagens_produto_id_produtos"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_produto_imagens")),
        sa.UniqueConstraint("arquivo_id", name=op.f("uq_produto_imagens_arquivo_id")),
    )
    op.create_index(op.f("ix_produto_imagens_produto_id"), "produto_imagens", ["produto_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_produto_imagens_produto_id"), table_name="produto_imagens")
    op.drop_table("produto_imagens")
    op.drop_index(op.f("ix_trabalho_tematicas_tematica_id"), table_name="trabalho_tematicas")
    op.drop_table("trabalho_tematicas")
    op.drop_index(op.f("ix_produtos_trabalho_id"), table_name="produtos")
    op.drop_index(op.f("ix_produtos_tipo_produto_id"), table_name="produtos")
    op.drop_index("ix_produtos_busca", table_name="produtos", postgresql_using="gin")
    op.drop_table("produtos")
    op.drop_index(op.f("ix_trabalhos_tipo_producao_id"), table_name="trabalhos")
    op.drop_index(op.f("ix_trabalhos_tematica_principal_id"), table_name="trabalhos")
    op.drop_index(op.f("ix_trabalhos_orientador_id"), table_name="trabalhos")
    op.drop_index(op.f("ix_trabalhos_local_id"), table_name="trabalhos")
    op.drop_index(op.f("ix_trabalhos_linha_pesquisa_id"), table_name="trabalhos")
    op.drop_index(op.f("ix_trabalhos_coorientador_id"), table_name="trabalhos")
    op.drop_index("ix_trabalhos_busca", table_name="trabalhos", postgresql_using="gin")
    op.drop_table("trabalhos")
    op.drop_index("uq_tipos_produto_nome_lower", table_name="tipos_produto")
    op.drop_table("tipos_produto")
    op.drop_index("uq_tipos_producao_nome_lower", table_name="tipos_producao")
    op.drop_table("tipos_producao")
    op.drop_index("uq_tematicas_nome_lower", table_name="tematicas")
    op.drop_table("tematicas")
    op.drop_index("uq_orientadores_nome_lower", table_name="orientadores")
    op.drop_table("orientadores")
    op.drop_index("uq_locais_estudo_nome_lower", table_name="locais_estudo")
    op.drop_table("locais_estudo")
    op.drop_index("uq_linhas_pesquisa_nome_lower", table_name="linhas_pesquisa")
    op.drop_table("linhas_pesquisa")
    op.drop_table("contas")
    op.drop_table("arquivos")
    for enum in ("finalidade_arquivo", "perfil_conta", "natureza_producao", "regra_produto"):
        op.execute(f"DROP TYPE {enum}")  # noqa: S608 -- nomes fixos, sem entrada externa
    op.execute("DROP FUNCTION normalizar_busca(text[])")
    op.execute("DROP FUNCTION normalizar_busca(text)")
    op.execute("DROP EXTENSION unaccent")
