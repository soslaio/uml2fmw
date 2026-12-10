# -*- coding: utf-8 -*-
"""Fixtures shared by the tests (the helpers they use are in ``support.py``)."""

import os

import pytest

from support import (EXAMPLES, HAS_NPM, HAS_PGSERVER, POSTGRES_URL_VARIABLE, embedded_postgres, external_postgres,
                     generate, npm_install, package_json)


@pytest.fixture
def write_xmi(tmp_path):
    """Write an XMI document with the given content inside <uml:Model> and return its path."""
    def write(content, after_model='', name='Test'):
        path = tmp_path / 'model.xmi'
        path.write_text(
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<xmi:XMI xmi:version="20131001" xmlns:xmi="http://www.omg.org/spec/XMI/20131001" '
            'xmlns:uml="http://www.eclipse.org/uml2/5.0.0/UML" xmlns:P="http:///schemas/P/1">\n'
            '<uml:Model xmi:id="model" name="%s">%s</uml:Model>%s</xmi:XMI>' % (name, content, after_model),
            encoding='utf-8')
        return str(path)
    return write


@pytest.fixture(scope='session')
def react_modules(tmp_path_factory):
    """node_modules of the generated React frontend, installed once per session (cached between runs)."""
    if not HAS_NPM:
        pytest.skip('npm is not installed')
    generator = generate(EXAMPLES[0], 'fastapi', tmp_path_factory.mktemp('react'))
    return npm_install(package_json(os.path.join(generator.destination, 'frontend')))


@pytest.fixture(scope='session')
def postgres(tmp_path_factory):
    """A PostgreSQL server for the tests; returns a function creating a new database (name -> PostgresDatabase).

    The server is the one in ``UML2FMW_TEST_POSTGRES_URL`` when that is set, else a temporary one started from
    the ``pgserver`` package (Python 3.12 only: it has no wheels for newer versions), else the tests are skipped.
    """
    url = os.environ.get(POSTGRES_URL_VARIABLE)
    if url:
        yield external_postgres(url)
    elif HAS_PGSERVER:
        create, stop = embedded_postgres(tmp_path_factory)
        yield create
        stop()
    else:
        pytest.skip('no PostgreSQL server: set %s to the URL of one (e.g. postgresql://postgres:secret@localhost/'
                    'postgres), or install pgserver (pip install pgserver, Python 3.12 only)' % POSTGRES_URL_VARIABLE)
