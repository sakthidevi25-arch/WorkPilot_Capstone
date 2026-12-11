from collections.abc import Generator
from functools import lru_cache

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings


class Base(DeclarativeBase):
    pass


@lru_cache
def get_engine():
    settings = get_settings()
    settings.ensure_directories()
    connect_args = {"check_same_thread": False} if settings.database_is_sqlite else {}
    return create_engine(
        settings.resolved_database_url,
        connect_args=connect_args,
        pool_pre_ping=True,
        future=True,
    )


@lru_cache
def get_session_factory() -> sessionmaker[Session]:
    return sessionmaker(bind=get_engine(), autoflush=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    session = get_session_factory()()
    try:
        yield session
    finally:
        session.close()


def _ensure_columns() -> None:
    """Apply small additive migrations for existing local databases."""
    engine = get_engine()
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())

    if "conversations" in tables:
        columns = {column["name"] for column in inspector.get_columns("conversations")}
        if "project_id" not in columns:
            with engine.begin() as connection:
                connection.execute(
                    text("ALTER TABLE conversations ADD COLUMN project_id VARCHAR(36)")
                )

    if "knowledge_documents" in tables:
        columns = {
            column["name"] for column in inspector.get_columns("knowledge_documents")
        }
        additions = {
            "github_repo": "VARCHAR(255)",
            "github_branch": "VARCHAR(120)",
            "github_error": "TEXT",
        }
        with engine.begin() as connection:
            for name, sql_type in additions.items():
                if name not in columns:
                    connection.execute(
                        text(f"ALTER TABLE knowledge_documents ADD COLUMN {name} {sql_type}")
                    )

    if "github_integrations" in tables:
        columns = {
            column["name"] for column in inspector.get_columns("github_integrations")
        }
        additions = {
            "account": "VARCHAR(255)",
            "last_validated_at": "DATETIME",
            "last_validation_status": "VARCHAR(24)",
            "last_validation_error": "TEXT",
            "permissions_json": "TEXT",
        }
        with engine.begin() as connection:
            for name, sql_type in additions.items():
                if name not in columns:
                    connection.execute(
                        text(f"ALTER TABLE github_integrations ADD COLUMN {name} {sql_type}")
                    )


def init_db() -> None:
    # Importing the models registers them on Base.metadata.
    from app.models import conversation, incident, knowledge  # noqa: F401

    Base.metadata.create_all(bind=get_engine())
    _ensure_columns()

    from app.services.identity import seed_defaults

    seed_defaults()

    from app.services.github_sync import bootstrap_environment_integration

    bootstrap_environment_integration(get_settings())
