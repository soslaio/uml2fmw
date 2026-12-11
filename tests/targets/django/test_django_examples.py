# -*- coding: utf-8 -*-
"""Generated Django projects work: migrations, system checks and the generated tests (SQLite and PostgreSQL).

The projects come with their initial migration: nothing here runs ``makemigrations`` before ``migrate``.
"""

import sys

import pytest

from support import (EA_XMI, EDGE_XMI, EXAMPLES, HAS_DJANGO, LONG_NAMES_MD, MIGRATIONS_MD, VP_XML, database_name,
                     generate, generate_codes, run, slow)

MANAGE = [sys.executable, 'manage.py']


def check_project(project, env=None):
    """System checks, the migrations are up to date with the models, they apply, and the project's own tests."""
    run(MANAGE + ['check', '--fail-level', 'WARNING'], cwd=project, env=env)
    run(MANAGE + ['makemigrations', '--check', '--dry-run'], cwd=project, env=env)
    run(MANAGE + ['migrate', '--noinput'], cwd=project, env=env)
    assert 'OK' in run(MANAGE + ['test', '--noinput'], cwd=project, env=env)


@slow
@pytest.mark.skipif(not HAS_DJANGO, reason='Django is not installed')
@pytest.mark.parametrize('example', EXAMPLES)
def test_django(tmp_path, example):
    generator = generate(example, 'django', tmp_path)
    check_project(generator.destination, {'DATABASE_URL': 'sqlite:///' + (tmp_path / 'db.sqlite3').as_posix()})


@slow
@pytest.mark.skipif(not HAS_DJANGO, reason='Django is not installed')
@pytest.mark.parametrize('example', EXAMPLES)
def test_django_postgresql(tmp_path, example, postgres):
    database = postgres(database_name('django', example))
    generator = generate(example, 'django', tmp_path)
    check_project(generator.destination, {'DATABASE_URL': database.url})


@pytest.mark.slow
@pytest.mark.skipif(not HAS_DJANGO, reason='Django is not installed')
@pytest.mark.parametrize('model', [EA_XMI, VP_XML, EDGE_XMI, MIGRATIONS_MD])
def test_generated_django_project_works(tmp_path, model):
    generator, _ = generate_codes(model, 'django', tmp_path)
    check_project(generator.destination, {'DATABASE_URL': 'sqlite:///' + (tmp_path / 'db.sqlite3').as_posix()})


@slow
@pytest.mark.skipif(not HAS_DJANGO, reason='Django is not installed')
@pytest.mark.parametrize('model, name', [(MIGRATIONS_MD, 'migrations'), (LONG_NAMES_MD, 'long_names')])
def test_django_postgresql_hard_cases(tmp_path, model, name, postgres):
    """Inheritance, cycles and abstract parents, and a package name that makes Django shorten the table names."""
    database = postgres(database_name('django', name))
    generator, _ = generate_codes(model, 'django', tmp_path)
    check_project(generator.destination, {'DATABASE_URL': database.url})


@slow
@pytest.mark.skipif(not HAS_DJANGO, reason='Django is not installed')
@pytest.mark.parametrize('diagram', ['Catalog', '2'])
def test_django_from_a_markdown_model(tmp_path, diagram):
    """examples/library.md has two Mermaid class diagrams: each one gives a working application."""
    generator = generate('library.md', 'django', tmp_path, diagram=diagram)
    check_project(generator.destination, {'DATABASE_URL': 'sqlite:///' + (tmp_path / 'db.sqlite3').as_posix()})


@slow
@pytest.mark.skipif(not HAS_DJANGO, reason='Django is not installed')
def test_django_subclasses_of_abstract_classes_keep_their_own_names_and_the_ordering(tmp_path):
    generator, _ = generate_codes(MIGRATIONS_MD, 'django', tmp_path)
    code = (
        'import django; django.setup()\n'
        'from hard_cases import models\n'
        'print(models.Task._meta.verbose_name, "|", models.Task._meta.ordering, "|",'
        ' models.Account._meta.verbose_name, "|", models.Account._meta.ordering, "|",'
        ' models.Receipt._meta.verbose_name, "|", models.Employee._meta.ordering)\n')
    output = run(MANAGE + ['shell', '-c', code], cwd=generator.destination, env={'DJANGO_DEBUG': 'true'})
    assert output.strip().splitlines()[-1] == "task | ['note'] | ledger account | ['note'] | receipt | ['name']"
