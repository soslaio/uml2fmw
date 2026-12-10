# -*- coding: utf-8 -*-
"""Generated Django projects work: migrations, system checks and the generated tests (SQLite and PostgreSQL)."""

import sys

import pytest

from support import (EA_XMI, EDGE_XMI, EXAMPLES, HAS_DJANGO, VP_XML, database_name, generate, generate_codes, run,
                     slow)


@slow
@pytest.mark.skipif(not HAS_DJANGO, reason='Django is not installed')
@pytest.mark.parametrize('example', EXAMPLES)
def test_django(tmp_path, example):
    generator = generate(example, 'django', tmp_path)
    project = generator.destination
    run([sys.executable, 'manage.py', 'makemigrations', generator.project.package], cwd=project)
    run([sys.executable, 'manage.py', 'check', '--fail-level', 'WARNING'], cwd=project)
    run([sys.executable, 'manage.py', 'makemigrations', '--check', '--dry-run'], cwd=project)
    assert 'OK' in run([sys.executable, 'manage.py', 'test', '--noinput'], cwd=project)


@slow
@pytest.mark.skipif(not HAS_DJANGO, reason='Django is not installed')
@pytest.mark.parametrize('example', EXAMPLES)
def test_django_postgresql(tmp_path, example, postgres):
    database = postgres(database_name('django', example))
    generator = generate(example, 'django', tmp_path)
    project = generator.destination
    env = {'DATABASE_URL': database.url}
    run([sys.executable, 'manage.py', 'makemigrations', generator.project.package], cwd=project, env=env)
    run([sys.executable, 'manage.py', 'migrate', '--noinput'], cwd=project, env=env)
    assert 'OK' in run([sys.executable, 'manage.py', 'test', '--noinput'], cwd=project, env=env)


@pytest.mark.slow
@pytest.mark.skipif(not HAS_DJANGO, reason='Django is not installed')
@pytest.mark.parametrize('model', [EA_XMI, VP_XML, EDGE_XMI])
def test_generated_django_project_works(tmp_path, model):
    generator, _ = generate_codes(model, 'django', tmp_path)
    project = generator.destination
    run([sys.executable, 'manage.py', 'makemigrations', generator.project.package], cwd=project)
    run([sys.executable, 'manage.py', 'check', '--fail-level', 'WARNING'], cwd=project)
    run([sys.executable, 'manage.py', 'makemigrations', '--check', '--dry-run'], cwd=project)
    output = run([sys.executable, 'manage.py', 'test', '--noinput'], cwd=project)
    assert 'OK' in output


@slow
@pytest.mark.skipif(not HAS_DJANGO, reason='Django is not installed')
@pytest.mark.parametrize('diagram', ['Catalog', '2'])
def test_django_from_a_markdown_model(tmp_path, diagram):
    """examples/library.md has two Mermaid class diagrams: each one gives a working application."""
    generator = generate('library.md', 'django', tmp_path, diagram=diagram)
    project = generator.destination
    run([sys.executable, 'manage.py', 'makemigrations', generator.project.package], cwd=project)
    run([sys.executable, 'manage.py', 'check', '--fail-level', 'WARNING'], cwd=project)
    run([sys.executable, 'manage.py', 'makemigrations', '--check', '--dry-run'], cwd=project)
    assert 'OK' in run([sys.executable, 'manage.py', 'test', '--noinput'], cwd=project)
