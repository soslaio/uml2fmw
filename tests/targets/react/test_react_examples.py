# -*- coding: utf-8 -*-
"""The generated React frontend works: TypeScript check and production build, and its end-to-end tests (jsdom +
Testing Library) against the generated FastAPI and Spring Boot APIs. Needs Node.js/npm; npm packages are cached in
``~/.cache/uml2fmw-tests``."""

import os
import shutil

import pytest

from support import (E2E_PASSWORD, EXAMPLES, HAS_FASTAPI, HAS_JAVA, free_port, generate, npm_install, package_json,
                     run, slow, start_fastapi, start_spring, wait_for)

E2E_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'e2e')
E2E_PACKAGES = ['vitest@^5', 'jsdom@^29', '@testing-library/react@^16', '@testing-library/dom@^10',
                '@testing-library/user-event@^14']
E2E_BACKENDS = [
    pytest.param('fastapi', start_fastapi, marks=pytest.mark.skipif(
        not HAS_FASTAPI, reason='FastAPI/SQLAlchemy are not installed'), id='fastapi'),
    pytest.param('spring', start_spring, marks=pytest.mark.skipif(
        not HAS_JAVA, reason='Java is not installed'), id='spring'),
]


@slow
@pytest.mark.parametrize('example', EXAMPLES)
def test_react(tmp_path, example, react_modules):
    generator = generate(example, 'fastapi', tmp_path)
    frontend = os.path.join(generator.destination, 'frontend')
    os.symlink(react_modules, os.path.join(frontend, 'node_modules'))
    output = run(['npm', 'run', 'build'], cwd=frontend)
    assert 'built in' in output
    assert os.path.exists(os.path.join(frontend, 'dist', 'index.html'))


@slow
@pytest.mark.parametrize('framework, start', E2E_BACKENDS)
@pytest.mark.parametrize('example', ['library.uml', 'hr_payroll.uml'])
def test_react_end_to_end(tmp_path, example, framework, start, react_modules):
    """The generated user interface works against the generated API (jsdom + Testing Library)."""
    generator = generate(example, framework, tmp_path)
    frontend = os.path.join(generator.destination, 'frontend')
    backend = os.path.join(generator.destination, 'backend')
    modules = npm_install(package_json(frontend), E2E_PACKAGES)
    os.symlink(modules, os.path.join(frontend, 'node_modules'))
    os.makedirs(os.path.join(frontend, 'e2e'))
    for name in ('harness.ts', os.path.splitext(example)[0] + '.test.tsx'):
        shutil.copy(os.path.join(E2E_DIR, name), os.path.join(frontend, 'e2e'))

    port = free_port()
    server = start(backend, tmp_path, port)
    try:
        wait_for(port)
        output = run(['npx', 'vitest', 'run', 'e2e', '--testTimeout=60000'], cwd=frontend,
                     env={'E2E_SERVER': 'http://127.0.0.1:%d' % port, 'E2E_ADMIN': 'admin',
                          'E2E_PASSWORD': E2E_PASSWORD, 'CI': '1'})
        assert 'passed' in output and 'failed' not in output
    finally:
        server.terminate()
        server.wait(timeout=30)
