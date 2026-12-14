from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import inspect

from app.db import Base, engine
from app.migrate import alembic_config, migrate


def drop_everything():
    Base.metadata.drop_all(engine)
    with engine.begin() as c:
        c.exec_driver_sql("DROP TABLE IF EXISTS alembic_version")


def differences():
    with engine.connect() as c:
        return compare_metadata(MigrationContext.configure(c), Base.metadata)


def test_migrations_build_the_schema_the_code_expects(fresh_db):
    drop_everything()
    migrate()
    assert differences() == []  # a model changed without a migration would show up here
    command.downgrade(alembic_config(), "base")
    assert inspect(engine).get_table_names() == ["alembic_version"]
    drop_everything()


def test_an_older_database_is_adopted(fresh_db):
    drop_everything()
    Base.metadata.tables["user"].create(engine)
    migrate()
    assert "alembic_version" in inspect(engine).get_table_names() and differences() == []
    drop_everything()
