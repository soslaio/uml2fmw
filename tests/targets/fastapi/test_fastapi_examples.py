# -*- coding: utf-8 -*-
"""Generated FastAPI backends work: their tests and an Alembic migration cycle (SQLite and PostgreSQL)."""

import os
import sys

import pytest

from support import (EA_XMI, EDGE_XMI, EXAMPLES, HAS_FASTAPI, LONG_IDENTIFIERS_MD, LONG_NAMES_MD, MIGRATIONS_MD,
                     VP_XML, database_name, generate, run, slow)

ALEMBIC = [sys.executable, '-m', 'alembic']


NAMES = """
import sqlalchemy as sa
from app import config, database, models
from app.security import models as security_models
engine = database.create_db_engine(config.DATABASE_URL)
inspector = sa.inspect(engine)
dialect = engine.dialect
wanted, found = set(), set()
for table in database.Base.metadata.sorted_tables:
    for fk in table.foreign_key_constraints:
        wanted.add((table.name, dialect.identifier_preparer.format_constraint(fk, _alembic_quote=False)))
    for fk in inspector.get_foreign_keys(table.name):
        found.add((table.name, fk['name']))
print('MISSING', sorted(wanted - found))
"""


def check_migration(backend, url):
    """The generated revision creates every table, matches the models and drops them again (no revision written)."""
    env = {'DATABASE_URL': url}
    assert not [f for f in os.listdir(os.path.join(backend, 'migrations', 'versions')) if f.endswith('.py')
                and f != '0001_initial.py']
    run(ALEMBIC + ['upgrade', 'head'], cwd=backend, env=env)
    assert 'No new upgrade operations detected' in run(ALEMBIC + ['check'], cwd=backend, env=env)
    # Alembic does not compare the names of foreign keys: they must be those of the naming convention
    assert 'MISSING []' in run([sys.executable, '-c', NAMES], cwd=backend, env=env)
    run(ALEMBIC + ['downgrade', 'base'], cwd=backend, env=env)
    run(ALEMBIC + ['upgrade', 'head'], cwd=backend, env=env)


@slow
@pytest.mark.skipif(not HAS_FASTAPI, reason='FastAPI/SQLAlchemy/Alembic are not installed')
@pytest.mark.parametrize('example', EXAMPLES)
def test_fastapi(tmp_path, example):
    generator = generate(example, 'fastapi', tmp_path, frontend='none')
    backend = os.path.join(generator.destination, 'backend')
    output = run([sys.executable, '-m', 'pytest', '-q', '-p', 'no:cacheprovider'], cwd=backend)
    assert ' passed' in output and 'skipped' not in output

    check_migration(backend, 'sqlite:///' + (tmp_path / 'migrations.db').as_posix())


@slow
@pytest.mark.skipif(not HAS_FASTAPI, reason='FastAPI/SQLAlchemy/Alembic are not installed')
@pytest.mark.parametrize('example', EXAMPLES)
def test_fastapi_postgresql(tmp_path, example, postgres):
    database = postgres(database_name('fastapi', example))
    generator = generate(example, 'fastapi', tmp_path, frontend='none')
    backend = os.path.join(generator.destination, 'backend')
    url = database.url
    output = run([sys.executable, '-m', 'pytest', '-q', '-p', 'no:cacheprovider'], cwd=backend,
                 env={'TEST_DATABASE_URL': url})
    assert ' passed' in output and 'failed' not in output
    # Migrations on PostgreSQL (after the tests, which leave the tables in place: start from an empty schema).
    run([sys.executable, '-c', 'from app import config, database, models; from app.security import models as m; '
                               'database.Base.metadata.drop_all(database.create_db_engine(config.DATABASE_URL))'],
        cwd=backend, env={'DATABASE_URL': url})
    check_migration(backend, url)


@pytest.mark.slow
@pytest.mark.skipif(not HAS_FASTAPI, reason='FastAPI/SQLAlchemy are not installed')
@pytest.mark.parametrize('model', [EA_XMI, VP_XML, EDGE_XMI])
def test_generated_fastapi_project_works(tmp_path, model):
    generator = generate(model, 'fastapi', tmp_path, frontend='none')
    output = run([sys.executable, '-m', 'pytest', '-q', '-p', 'no:cacheprovider'],
                 cwd=os.path.join(generator.destination, 'backend'))
    assert ' passed' in output and 'failed' not in output


@slow
@pytest.mark.skipif(not HAS_FASTAPI, reason='FastAPI/SQLAlchemy/Alembic are not installed')
@pytest.mark.parametrize('model', [MIGRATIONS_MD, LONG_NAMES_MD, LONG_IDENTIFIERS_MD])
def test_fastapi_migration_of_hard_cases(tmp_path, model):
    """Self reference, cycle, many-to-many, enumeration, joined tables and long names, on SQLite."""
    generator = generate(model, 'fastapi', tmp_path, frontend='none')
    check_migration(os.path.join(generator.destination, 'backend'), 'sqlite:///' + (tmp_path / 'hard.db').as_posix())


@slow
@pytest.mark.skipif(not HAS_FASTAPI, reason='FastAPI/SQLAlchemy/Alembic are not installed')
@pytest.mark.parametrize('model', [MIGRATIONS_MD, LONG_NAMES_MD, LONG_IDENTIFIERS_MD])
def test_fastapi_migration_of_hard_cases_postgresql(tmp_path, model, postgres):
    database = postgres(database_name('fastapi', os.path.basename(model)))
    generator = generate(model, 'fastapi', tmp_path, frontend='none')
    check_migration(os.path.join(generator.destination, 'backend'), database.url)
