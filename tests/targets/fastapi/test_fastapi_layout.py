# -*- coding: utf-8 -*-
"""The files of a generated FastAPI project (and of its React frontend)."""

import json
import os

from support import LIBRARY_XMI, OPERATIONS_MD, all_files, generate, generate_codes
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


def test_fastapi_operations_are_not_implemented_methods(tmp_path, caplog):
    generator, codes = generate_codes(OPERATIONS_MD, 'fastapi', tmp_path, frontend='none')
    models = codes[os.path.join(generator.destination, 'backend', 'app', 'models.py')]
    compile(models, 'models.py', 'exec')
    header = models.split('class ')[0]
    assert 'import datetime\n' in header and 'import typing\n' in header
    assert "    def late_fee(self, days: int) -> float:\n        raise NotImplementedError('Loan.late_fee is not " \
           "implemented yet')\n" in models
    assert "def renew(self, who: 'Member', state: 'enums.Status', until: datetime.date, notes: list[str]) -> bool:" \
        in models
    assert "    @staticmethod\n    def next_code() -> str:\n" in models
    assert "def is_active(self) -> bool:" in models and "def describe(self, item: typing.Any, amount: typing.Any)" \
        in models
    assert models.count('def price(') == 1
    for skipped in ('def save(', 'def to_string(', 'def get_name('):
        assert skipped not in models
    assert 'Operation "Loan.save" is not generated' in caplog.text


def test_fastapi_operations_do_not_change_the_api_or_the_database(tmp_path):
    from uml2fmw.readers import load_project
    plain = open(OPERATIONS_MD, encoding='utf-8').read()
    for line in plain.splitlines():
        if line.startswith('        +') and '(' in line:
            plain = plain.replace(line + '\n', '')
    stripped = tmp_path / 'plain.md'
    stripped.write_text(plain, encoding='utf-8')
    assert not any(c.operations for c in load_project(str(stripped)).classes)
    with_methods, _ = generate_codes(OPERATIONS_MD, 'fastapi', tmp_path / 'with')
    without, _ = generate_codes(str(stripped), 'fastapi', tmp_path / 'without')
    # The marker has the path of the model and the README the warnings of the generator.
    different = [f for f in all_files(with_methods.destination) if f not in ('.uml2fmw', 'README.md')
                 and open(os.path.join(with_methods.destination, f), 'rb').read() !=
                 open(os.path.join(without.destination, f), 'rb').read()]
    assert different == [os.path.join('backend', 'app', 'models.py')], different


ABSTRACT_MD = '''```mermaid
classDiagram
    class Auditable {
        <<abstract>>
        +String note
        +touch() Boolean
        +stamp() String
    }
    class Document {
        +String title
        +stamp() String
        +open()
    }
    class Invoice {
        +Real total
    }
    Auditable <|-- Document
    Document <|-- Invoice
```
'''


def test_fastapi_methods_of_abstract_classes_are_copied_into_the_concrete_ones(tmp_path):
    model = tmp_path / 'abstract.md'
    model.write_text(ABSTRACT_MD, encoding='utf-8')
    generator, codes = generate_codes(str(model), 'fastapi', tmp_path / 'out', frontend='none')
    models = codes[os.path.join(generator.destination, 'backend', 'app', 'models.py')]
    document = models.split('class Document')[1].split('\nclass ')[0]
    assert document.count('def stamp(') == 1 and document.count('def touch(') == 1 and 'def open(' in document
    assert 'class Auditable' not in models
    # Invoice gets them by inheriting from Document.
    assert 'def touch(' not in models.split('class Invoice')[1]
