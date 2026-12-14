"""Bring the database to the current schema on startup (Alembic)."""
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect

from .db import Base, engine

ROOT = Path(__file__).resolve().parent.parent


def alembic_config() -> Config:
    cfg = Config()
    cfg.set_main_option("script_location", str(ROOT / "migrations"))
    return cfg


def migrate() -> None:
    tables = set(inspect(engine).get_table_names())
    if tables and "alembic_version" not in tables:
        # a database from before migrations: only ever missing whole tables, so add those and adopt it
        Base.metadata.create_all(engine)
        command.stamp(alembic_config(), "head")
    else:
        command.upgrade(alembic_config(), "head")
