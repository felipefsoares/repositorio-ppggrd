import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config

from app.core.config import get_settings
from app.modules.classificacoes import models as classificacoes_models
from app.modules.contas import models as contas_models
from app.modules.produtos import models as produtos_models
from app.modules.trabalhos import models as trabalhos_models
from app.shared.base_model import Base

# Importar os quatro módulos registra todas as tabelas em Base.metadata.
MODULOS_DE_MODELOS = (contas_models, classificacoes_models, trabalhos_models, produtos_models)

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# "%" precisa ser duplicado: o valor passa pelo ConfigParser, que interpreta interpolação.
config.set_main_option("sqlalchemy.url", get_settings().database_url.get_secret_value().replace("%", "%%"))

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    context.configure(
        url=config.get_main_option("sqlalchemy.url"),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    conectavel = async_engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    async with conectavel.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await conectavel.dispose()


def run_migrations_online() -> None:
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
