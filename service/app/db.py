from pathlib import Path

from sqlalchemy import Engine, event, inspect, text
from sqlmodel import SQLModel, create_engine

from service.app import models as _models  # noqa: F401
from service.app.settings import ServiceSettings


REVIEW_TABLES = ("jobs", "review_sessions", "review_drafts", "edit_history", "rules")


def create_review_engine(db_path: Path | str | None = None) -> Engine:
    """Create a SQLite engine with foreign-key enforcement enabled."""

    path = Path(db_path) if db_path is not None else ServiceSettings().review_db_path
    path.parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(
        f"sqlite:///{path.as_posix()}",
        connect_args={"check_same_thread": False},
    )

    @event.listens_for(engine, "connect")
    def _enable_foreign_keys(dbapi_connection, _connection_record):  # type: ignore[no-untyped-def]
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    return engine


def init_review_schema(engine: Engine) -> None:
    """Apply the v1 review-tooling schema."""

    SQLModel.metadata.create_all(engine)


def drop_review_schema(engine: Engine) -> None:
    """Drop the v1 review-tooling schema in the documented rollback order."""

    statements = (
        "DROP TABLE IF EXISTS edit_history",
        "DROP TABLE IF EXISTS review_drafts",
        "DROP TABLE IF EXISTS review_sessions",
        "DROP TABLE IF EXISTS jobs",
        "DROP TABLE IF EXISTS rules",
    )
    with engine.begin() as connection:
        for statement in statements:
            connection.execute(text(statement))


def review_schema_exists(engine: Engine) -> bool:
    inspector = inspect(engine)
    return set(REVIEW_TABLES).issubset(set(inspector.get_table_names()))
