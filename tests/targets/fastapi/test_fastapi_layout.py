# -*- coding: utf-8 -*-
"""The files of a generated FastAPI project (and of its React frontend)."""

import json
import os

from support import LIBRARY_XMI, all_files, generate, generate_codes
from uml2fmw.generator import MARKER_FILE


def test_fastapi_layout(tmp_path):
    generator, codes = generate_codes(LIBRARY_XMI, 'fastapi', tmp_path)
    files = all_files(generator.destination)
    for expected in ('README.md', 'Dockerfile', 'docker-compose.yml', '.env.example', 'backend/requirements.txt',
                     'backend/alembic.ini', 'backend/migrations/env.py', 'backend/app/main.py',
                     'backend/app/models.py', 'backend/app/schemas.py', 'backend/app/enums.py',
                     'backend/tests/test_api.py', 'frontend/package.json', 'frontend/src/App.tsx',
                     'frontend/src/generated/models.ts', 'frontend/src/generated/types.ts'):
        assert expected in files
    routers = sorted(f for f in files if f.startswith('backend/app/routers/'))
    assert routers == ['backend/app/routers/%s.py' % n for n in
                       ('__init__', 'author', 'book', 'copy', 'loan', 'member', 'publisher')]
    main = open(os.path.join(generator.destination, 'backend', 'app', 'main.py')).read()
    assert 'StaticFiles' in main
    dockerfile = open(os.path.join(generator.destination, 'Dockerfile')).read()
    assert 'FROM node' in dockerfile and 'npm run build' in dockerfile
    assert 'frontend: react' in open(os.path.join(generator.destination, MARKER_FILE)).read()
    package = json.load(open(os.path.join(generator.destination, 'frontend', 'package.json')))
    assert package['name'] == 'library-frontend'


def test_fastapi_security_files(tmp_path):
    generator, _ = generate_codes(LIBRARY_XMI, 'fastapi', tmp_path)
    files = all_files(generator.destination)
    for expected in ('backend/app/security/auth.py', 'backend/app/security/permissions.py',
                     'backend/app/security/routes.py', 'backend/app/security/headers.py', 'backend/app/manage.py',
                     'backend/tests/test_security.py', 'frontend/src/auth.tsx', 'frontend/src/components/LoginPage.tsx',
                     'frontend/src/components/admin/UsersPage.tsx', 'frontend/src/components/admin/AuditPage.tsx',
                     '.github/workflows/ci.yml'):
        assert expected in files, expected


def test_fastapi_without_frontend(tmp_path):
    generator = generate(LIBRARY_XMI, 'fastapi', tmp_path, frontend='none')
    files = all_files(generator.destination)
    assert not [f for f in files if f.startswith('frontend/')]
    assert 'StaticFiles' not in open(os.path.join(generator.destination, 'backend', 'app', 'main.py')).read()
    assert 'FROM node' not in open(os.path.join(generator.destination, 'Dockerfile')).read()
