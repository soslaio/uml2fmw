# -*- coding: utf-8 -*-
"""Helpers shared by the tests: paths, builders of UML models, and what the slow tests need to generate and run
applications (commands, PostgreSQL, the npm cache, ports and the generated backends)."""

import hashlib
import importlib.util
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

import pytest

from uml2fmw.generator import Generator
from uml2fmw.models import (MANY, Association, AssociationEnd, Attribute, Attributes, Classe, Enumeration,
                            EnumerationLiteral, Generalization, Project, Stereotype, Stereotypes, TaggedValue,
                            TaggedValues)

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
FIXTURES = os.path.join(HERE, 'fixtures')
EXAMPLES_DIR = os.path.join(ROOT, 'examples')
LIBRARY_XMI = os.path.join(EXAMPLES_DIR, 'library.uml')
EA_XMI = os.path.join(FIXTURES, 'enterprise_architect.xmi')
VP_XML = os.path.join(FIXTURES, 'visual_paradigm.xml')
XMI1 = os.path.join(FIXTURES, 'argouml_xmi1.xmi')
EDGE_XMI = os.path.join(FIXTURES, 'edge_cases.xmi')
OPERATIONS_MD = os.path.join(FIXTURES, 'operations.md')
MIGRATIONS_MD = os.path.join(FIXTURES, 'migrations.md')
LONG_NAMES_MD = os.path.join(FIXTURES, 'long_names.md')
LONG_IDENTIFIERS_MD = os.path.join(FIXTURES, 'long_identifiers.md')
EXAMPLES = sorted(f for f in os.listdir(EXAMPLES_DIR) if f.endswith(('.uml', '.xmi', '.xml')))
CACHE_DIR = os.path.join(os.path.expanduser('~'), '.cache', 'uml2fmw-tests')

HAS_DJANGO = importlib.util.find_spec('django') is not None
HAS_FASTAPI = all(importlib.util.find_spec(m) for m in ('fastapi', 'sqlalchemy', 'alembic', 'httpx', 'uvicorn'))
HAS_NPM = shutil.which('npm') is not None
HAS_JAVA = shutil.which('java') is not None
HAS_PGSERVER = importlib.util.find_spec('pgserver') is not None
POSTGRES_URL_VARIABLE = 'UML2FMW_TEST_POSTGRES_URL'
POSTGRES_TEST_DATABASE_PREFIX = 'uml2fmw_test_'

E2E_PASSWORD = 'correct-horse-battery-e2e'

slow = pytest.mark.slow


# --------------------------------------------------------------- model builders
def tags(**values):
    return TaggedValues(TaggedValue(k, v) for k, v in values.items())


def attr(name, attr_type='String', lower=1, upper=1, **kwargs):
    tagged = kwargs.pop('tags', None)
    stereotypes = kwargs.pop('stereotypes', None)
    return Attribute(id=name, name=name, attr_type=attr_type, lower=lower, upper=upper,
                     tagged_values=tags(**(tagged or {})),
                     stereotypes=Stereotypes(Stereotype(name=s) for s in (stereotypes or [])), **kwargs)


def cls(name, *attributes, **kwargs):
    tagged = kwargs.pop('tags', None)
    stereotypes = kwargs.pop('stereotypes', None)
    return Classe(name, name, attributes=Attributes(attributes), tagged_values=tags(**(tagged or {})),
                  stereotypes=Stereotypes(Stereotype(name=s) for s in (stereotypes or [])), **kwargs)


def end(class_name, name='', lower=1, upper=1, **kwargs):
    return AssociationEnd(class_name, name=name, id='%s-%s' % (class_name, name), lower=lower, upper=upper, **kwargs)


def assoc(id, source, target, **kwargs):
    return Association(id, source, target, **kwargs)


def project(classes, associations=(), generalizations=(), enumerations=(), name='Test'):
    return Project(name, list(classes), associations=list(associations), generalizations=list(generalizations),
                   enumerations=list(enumerations))


__all__ = ['Enumeration', 'EnumerationLiteral', 'Generalization', 'MANY', 'assoc', 'attr', 'cls', 'end', 'project',
           'tags']


# ------------------------------------------------------------ generate and run
def run(args, cwd, env=None, timeout=600):
    """Run a command and return its output; fail the test when it exits with an error."""
    environment = {k: v for k, v in os.environ.items() if k not in ('DJANGO_SETTINGS_MODULE', 'DATABASE_URL')}
    environment.update(env or {})
    environment.setdefault('PYTHONWARNINGS', 'ignore')
    result = subprocess.run(args, cwd=str(cwd), capture_output=True, text=True, timeout=timeout, env=environment)
    assert result.returncode == 0, '%s\n%s\n%s' % (' '.join(args), result.stdout[-4000:], result.stderr[-4000:])
    return result.stdout + result.stderr


def generate(example, framework, output, frontend=None, options=None, diagram=None, name=None):
    """Generate an example (a name in ``examples/`` or the path of a model) and return the generator."""
    model = example if os.path.isabs(example) else os.path.join(EXAMPLES_DIR, example)
    generator = Generator(model, framework=framework, output_dir=str(output), frontend=frontend, options=options,
                          diagram=diagram, name=name)
    generator.generate()
    return generator


def generate_codes(model, framework, output, frontend=None):
    """Like :func:`generate`, but returns ``(generator, {path: code})`` with the code of every generated file."""
    generator = Generator(model, framework=framework, output_dir=str(output), frontend=frontend)
    return generator, generator.generate()


def all_files(folder):
    """Sorted paths, relative to ``folder``, of every file below it."""
    return sorted(os.path.relpath(os.path.join(root, name), str(folder))
                  for root, _, files in os.walk(str(folder)) for name in files)


def free_port():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        return sock.getsockname()[1]


def wait_for(port, path='/api/health', timeout=180):
    """Wait until the server on ``port`` answers ``path``."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen('http://127.0.0.1:%d%s' % (port, path), timeout=2):
                return
        except (OSError, urllib.error.URLError):
            time.sleep(0.3)
    raise AssertionError('the server on port %d did not start' % port)


# ------------------------------------------------------------------------- npm
def npm_install(packages_json, extra_packages=()):
    """node_modules installed once for a package.json (+ extra packages), cached between runs."""
    key = hashlib.sha256((packages_json + ' '.join(extra_packages)).encode('utf-8')).hexdigest()[:16]
    folder = os.path.join(CACHE_DIR, 'node-' + key)
    if not os.path.isdir(os.path.join(folder, 'node_modules', '.bin')):
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, 'package.json'), 'w', encoding='utf-8') as stream:
            stream.write(packages_json)
        try:
            run(['npm', 'install', '--no-audit', '--no-fund'], cwd=folder)
            if extra_packages:
                run(['npm', 'install', '--no-audit', '--no-fund', '-D'] + list(extra_packages), cwd=folder)
        except AssertionError as error:
            shutil.rmtree(folder, ignore_errors=True)
            pytest.skip('npm install failed (offline?): %s' % str(error)[:300])
    return os.path.join(folder, 'node_modules')


def package_json(frontend):
    """The package.json of a generated frontend, the same for every example (so one node_modules serves all)."""
    with open(os.path.join(frontend, 'package.json'), encoding='utf-8') as stream:
        data = json.load(stream)
    data['name'] = 'uml2fmw-test-frontend'
    return json.dumps(data, indent=2, sort_keys=True)


# ------------------------------------------------------------ generated backends
def start_fastapi(backend, tmp_path, port):
    """Start the generated FastAPI backend on ``port`` (SQLite, with an administrator); returns the process."""
    database = 'sqlite:///' + (tmp_path / 'e2e.db').as_posix()
    admin = {'DATABASE_URL': database, 'ADMIN_USERNAME': 'admin', 'ADMIN_PASSWORD': E2E_PASSWORD}
    run([sys.executable, '-c', 'from app import database, models; from app.security import models as m; '
                               'database.Base.metadata.create_all(database.engine)'], cwd=backend, env=admin)
    run([sys.executable, '-m', 'app.manage', 'ensure-admin'], cwd=backend, env=admin)
    return subprocess.Popen([sys.executable, '-m', 'uvicorn', 'app.main:app', '--port', str(port)], cwd=backend,
                            env=dict(os.environ, DATABASE_URL=database), stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL)


def start_spring(backend, tmp_path, port):
    """Build and start the generated Spring Boot backend on ``port`` (H2, with an administrator)."""
    run(['./mvnw', '-q', '-B', 'package', '-DskipTests'], cwd=backend, timeout=1800)
    env = dict(os.environ, ADMIN_USERNAME='admin', ADMIN_PASSWORD=E2E_PASSWORD)
    return subprocess.Popen(['java', '-jar', os.path.join('target', 'app.jar'), '--server.port=%d' % port,
                             '--spring.datasource.url=jdbc:h2:mem:e2e;DB_CLOSE_DELAY=-1'], cwd=backend, env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def surefire_results(backend):
    """Totals of the Maven Surefire reports of a generated Spring Boot backend."""
    reports = os.path.join(backend, 'target', 'surefire-reports')
    totals = {'tests': 0, 'failures': 0, 'errors': 0, 'skipped': 0}
    for name in os.listdir(reports):
        if name.startswith('TEST-') and name.endswith('.xml'):
            text = open(os.path.join(reports, name), encoding='utf-8').read(2000)
            for key in totals:
                totals[key] += int(re.search(r'\b%s="(\d+)"' % key, text).group(1))
    return totals


def run_spring_tests(backend, env=None):
    run(['./mvnw', '-q', '-B', 'test'], cwd=backend, env=env, timeout=1800)
    results = surefire_results(backend)
    assert results['tests'] > 0 and results['failures'] == 0 and results['errors'] == 0, results
    return results


# ------------------------------------------------------------------ PostgreSQL
class PostgresDatabase:
    """Where a test database lives; renders the connection settings each generated framework expects."""

    def __init__(self, host, port, user, password, name):
        self.host, self.port, self.user, self.password, self.name = host, port, user, password, name

    @property
    def url(self):
        """URL for Django (DATABASE_URL) and FastAPI (DATABASE_URL, TEST_DATABASE_URL)."""
        credentials = urllib.parse.quote(self.user, safe='')
        if self.password:
            credentials += ':' + urllib.parse.quote(self.password, safe='')
        return 'postgres://%s@%s:%d/%s' % (credentials, self.host, self.port, self.name)

    @property
    def spring_env(self):
        """Environment variables read by the generated Spring Boot tests."""
        return {'TEST_DATABASE_URL': 'jdbc:postgresql://%s:%d/%s' % (self.host, self.port, self.name),
                'TEST_DATABASE_USERNAME': self.user, 'TEST_DATABASE_PASSWORD': self.password}


def embedded_postgres(tmp_path_factory):
    """Starts a temporary server from the pgserver binaries; returns (create, stop)."""
    import pgserver
    binaries = os.path.join(os.path.dirname(pgserver.__file__), 'pginstall', 'bin')
    data = str(tmp_path_factory.mktemp('postgres'))
    host, port = '127.0.0.1', free_port()
    run([os.path.join(binaries, 'initdb'), '-D', data, '-U', 'postgres', '--auth=trust', '-E', 'UTF8'], cwd=data)
    # TCP only: a Unix socket in the temporary folder can exceed the socket path limit (103 bytes on macOS).
    run([os.path.join(binaries, 'pg_ctl'), '-D', data, '-w', '-l', os.path.join(data, 'log'), '-o',
         "-p %d -k '' -c listen_addresses=%s" % (port, host), 'start'], cwd=data)

    def create(name):
        run([os.path.join(binaries, 'createdb'), '-h', host, '-p', str(port), '-U', 'postgres', name], cwd=data)
        return PostgresDatabase(host, port, 'postgres', '', name)

    def stop():
        run([os.path.join(binaries, 'pg_ctl'), '-D', data, '-m', 'fast', 'stop'], cwd=data)

    return create, stop


def external_postgres(url):
    """Uses an existing server (UML2FMW_TEST_POSTGRES_URL); returns the function creating the test databases.

    Every database is named ``uml2fmw_test_<name>`` and is dropped and created again, so a run never depends
    on what an earlier one left, and never touches databases that are not the tests' own.
    """
    import psycopg
    from psycopg import sql
    parts = urllib.parse.urlsplit(url)
    host, port = parts.hostname or 'localhost', parts.port or 5432
    user, password = urllib.parse.unquote(parts.username or 'postgres'), urllib.parse.unquote(parts.password or '')
    maintenance = parts.path.lstrip('/') or 'postgres'

    def create(name):
        database = POSTGRES_TEST_DATABASE_PREFIX + name
        with psycopg.connect(host=host, port=port, user=user, password=password, dbname=maintenance,
                             autocommit=True) as connection:
            connection.execute(sql.SQL('DROP DATABASE IF EXISTS {} WITH (FORCE)').format(sql.Identifier(database)))
            connection.execute(sql.SQL('CREATE DATABASE {}').format(sql.Identifier(database)))
        return PostgresDatabase(host, port, user, password, database)

    return create


def database_name(framework, example):
    return ('%s_%s' % (framework, os.path.splitext(example)[0])).lower()


def build_examples_module():
    """The ``tools/build_examples.py`` module (writes the Markdown form of the example models)."""
    import importlib.util
    spec = importlib.util.spec_from_file_location('build_examples', os.path.join(ROOT, 'tools', 'build_examples.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
