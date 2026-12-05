from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError

import database.models
from database.base import Base
from database.db_config import migration_database_url


config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata
migration_url = migration_database_url()


def run_migrations_offline():
    context.configure(
        url=migration_url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
        compare_server_default=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online():
    engine: Engine = create_engine(
        migration_url,
        pool_pre_ping=True,
        hide_parameters=True,
    )
    try:
        with engine.connect() as connection:
            context.configure(
                connection=connection,
                target_metadata=target_metadata,
                compare_type=True,
                compare_server_default=True,
            )

            with context.begin_transaction():
                context.run_migrations()
    except SQLAlchemyError as exc:
        original_error = getattr(exc, "orig", None)
        sqlstate = (
            getattr(original_error, "sqlstate", None)
            or getattr(original_error, "pgcode", None)
        )
        statement = getattr(exc, "statement", None)
        details = []
        if sqlstate:
            details.append(f"SQLSTATE {sqlstate}")
        if statement:
            statement = " ".join(statement.split())
            details.append(f"requête (paramètres masqués) : {statement[:400]}")
            if len(statement) > 400:
                details[-1] += "…"
        diagnostic = f"; {'; '.join(details)}" if details else ""
        raise RuntimeError(
            "Échec de la migration PostgreSQL "
            f"({type(exc).__name__}){diagnostic}; "
            "détails de connexion et paramètres masqués."
        ) from None
    finally:
        engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
