from pathlib import Path

from sqlalchemy import URL, Engine, event
from sqlmodel import SQLModel, create_engine


def open_database(path: Path) -> Engine:
    engine = create_engine(
        URL.create("sqlite", database=str(path)),
        connect_args={"check_same_thread": False, "timeout": 10},
    )

    @event.listens_for(engine, "connect")
    def configure(connection, _record) -> None:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA journal_mode = WAL")

    SQLModel.metadata.create_all(engine)
    return engine
