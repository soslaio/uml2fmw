"""Database engine, sessions and declarative base."""

import sqlalchemy as sa
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from . import config

# Predictable constraint names, needed by Alembic to alter them later.
NAMING_CONVENTION = {
    'ix': 'ix_%(column_0_label)s',
    'uq': 'uq_%(table_name)s_%(column_0_name)s',
    'ck': 'ck_%(table_name)s_%(constraint_name)s',
    'fk': 'fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s',
    'pk': 'pk_%(table_name)s',
}


class Base(DeclarativeBase):
    metadata = sa.MetaData(naming_convention=NAMING_CONVENTION)


def _enable_sqlite_foreign_keys(dbapi_connection, connection_record):
    # SQLite ignores foreign keys (and their ON DELETE rules) unless asked.
    cursor = dbapi_connection.cursor()
    cursor.execute('PRAGMA foreign_keys=ON')
    cursor.close()


def create_db_engine(url, **kwargs):
    """SQLAlchemy engine for ``url`` (foreign keys enabled on SQLite)."""
    if url.startswith('sqlite'):
        kwargs.setdefault('connect_args', {'check_same_thread': False})
    engine = sa.create_engine(url, echo=config.SQL_ECHO, **kwargs)
    if engine.dialect.name == 'sqlite':
        sa.event.listen(engine, 'connect', _enable_sqlite_foreign_keys)
    return engine


engine = create_db_engine(config.DATABASE_URL)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db():
    """FastAPI dependency providing a database session per request."""
    with SessionLocal() as session:
        yield session
