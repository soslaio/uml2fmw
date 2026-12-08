# -*- coding: utf-8 -*-
"""End-to-end generation tests."""

import importlib.util
import json
import os
import subprocess
import sys

import pytest

from conftest import EA_XMI, EDGE_XMI, LIBRARY_XMI, ROOT, VP_XML, XMI1
from uml2fmw.cli import main
from uml2fmw.generator import MARKER_FILE, Generator, GeneratorError, available_frameworks

HAS_DJANGO = importlib.util.find_spec('django') is not None
HAS_FASTAPI = all(importlib.util.find_spec(m) for m in ('fastapi', 'sqlalchemy', 'httpx'))
HAS_PYRAMID_STACK = all(importlib.util.find_spec(m) for m in ('pyramid', 'sqlalchemy', 'colanderalchemy', 'deform',
                                                              'zope.sqlalchemy', 'pyramid_jinja2', 'pyramid_tm'))


def generate(model, framework, output):
    generator = Generator(model, framework=framework, output_dir=str(output))
    return generator, generator.generate()


def run(args, cwd):
    env = {k: v for k, v in os.environ.items() if k != 'DJANGO_SETTINGS_MODULE'}
    env['PYTHONWARNINGS'] = 'ignore'
    result = subprocess.run([sys.executable] + args, cwd=str(cwd), capture_output=True, text=True, timeout=300,
                            env=env)
    assert result.returncode == 0, '%s\n%s\n%s' % (' '.join(args), result.stdout, result.stderr)
    return result.stdout + result.stderr


def all_files(folder):
    return sorted(os.path.relpath(os.path.join(root, name), str(folder))
                  for root, _, files in os.walk(str(folder)) for name in files)


def test_available_frameworks():
    assert available_frameworks() == ['django', 'fastapi', 'pyramid', 'spring']


@pytest.mark.parametrize('model, framework', [
    (LIBRARY_XMI, 'django'), (EA_XMI, 'django'), (VP_XML, 'django'), (EDGE_XMI, 'django'),
    (LIBRARY_XMI, 'fastapi'), (EA_XMI, 'fastapi'), (VP_XML, 'fastapi'), (EDGE_XMI, 'fastapi'),
    # The Pyramid scaffold uses the UML names as they are, so they must be valid Python identifiers.
    (LIBRARY_XMI, 'pyramid'), (EA_XMI, 'pyramid'), (VP_XML, 'pyramid'),
])
def test_generated_code_compiles(tmp_path, model, framework):
    generator, codes = generate(model, framework, tmp_path)
    files = all_files(generator.destination)
    assert not [f for f in files if f.endswith(('.u2p', '.j2')) or '+package+' in f or '+model+' in f]
    assert MARKER_FILE in files
    for path, code in codes.items():
        if path.endswith('.py'):
            compile(code, path, 'exec')
            assert code == code.rstrip() + '\n' and '\n\n\n\n' not in code


def test_django_layout(tmp_path):
    generator, _ = generate(LIBRARY_XMI, 'django', tmp_path)
    files = all_files(generator.destination)
    for expected in ('manage.py', 'requirements.txt', 'README.md', 'config/settings.py', 'config/urls.py',
                     'library/models.py', 'library/admin.py', 'library/forms.py', 'library/views.py',
                     'library/urls.py', 'library/tests.py', 'library/migrations/__init__.py',
                     'library/templates/library/base.html', 'library/static/library/style.css'):
        assert expected in files
    settings = open(os.path.join(generator.destination, 'config', 'settings.py')).read()
    assert "'library.apps.LibraryConfig'" in settings
    assert "SECRET_KEY = os.environ.get('DJANGO_SECRET_KEY', '')" in settings
    assert "SECRET_KEY = 'django-insecure-" in settings  # development only
    assert "raise ImproperlyConfigured('Set the DJANGO_SECRET_KEY" in settings


def test_fastapi_layout(tmp_path):
    generator, codes = generate(LIBRARY_XMI, 'fastapi', tmp_path)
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


def test_security_files(tmp_path):
    generator, _ = generate(LIBRARY_XMI, 'fastapi', tmp_path)
    files = all_files(generator.destination)
    for expected in ('backend/app/security/auth.py', 'backend/app/security/permissions.py',
                     'backend/app/security/routes.py', 'backend/app/security/headers.py', 'backend/app/manage.py',
                     'backend/tests/test_security.py', 'frontend/src/auth.tsx', 'frontend/src/components/LoginPage.tsx',
                     'frontend/src/components/admin/UsersPage.tsx', 'frontend/src/components/admin/AuditPage.tsx',
                     '.github/workflows/ci.yml'):
        assert expected in files, expected
    generator, _ = generate(LIBRARY_XMI, 'django', tmp_path / 'django')
    files = all_files(generator.destination)
    for expected in ('audit/models.py', 'audit/migrations/0001_initial.py', 'library/roles.py', 'library/security.py',
                     'library/management/commands/ensure_admin.py', 'templates/registration/login.html',
                     'config/security.py', '.github/workflows/ci.yml'):
        assert expected in files, expected
    generator, _ = generate(VP_XML, 'pyramid', tmp_path / 'pyramid')
    files = all_files(generator.destination)
    for expected in ('loja/security.py', 'loja/permissions.py', 'loja/views/auth.py', 'loja/scripts/users.py',
                     'loja/templates/login.jinja2', '.github/workflows/ci.yml'):
        assert expected in files, expected


def test_spring_layout(tmp_path):
    generator = Generator(LIBRARY_XMI, framework='spring', output_dir=str(tmp_path),
                          options={'java_package': 'org.acme.library'})
    generator.generate()
    files = all_files(generator.destination)
    java = 'backend/src/main/java/org/acme/library/'
    for expected in ('Dockerfile', 'docker-compose.yml', 'README.md', '.github/workflows/ci.yml', 'backend/pom.xml',
                     'backend/mvnw', 'backend/.mvn/wrapper/maven-wrapper.properties',
                     java + 'Application.java', java + 'domain/Book.java', java + 'domain/Person.java',
                     java + 'domain/CopyStatus.java', java + 'repository/BookRepository.java',
                     java + 'dto/BookDto.java', java + 'web/BookController.java',
                     java + 'security/Permissions.java', java + 'config/SecurityConfig.java',
                     'backend/src/main/resources/db/migration/h2/V1__initial_schema.sql',
                     'backend/src/main/resources/db/migration/postgresql/V1__initial_schema.sql',
                     'backend/src/test/java/org/acme/library/SecurityTests.java', 'frontend/src/App.tsx'):
        assert expected in files, expected
    # Abstract classes get no repository/controller; no placeholder is left.
    assert java + 'web/PersonController.java' not in files
    assert not [f for f in files if '+' in f]
    assert os.access(os.path.join(generator.destination, 'backend', 'mvnw'), os.X_OK)
    book = open(os.path.join(generator.destination, java, 'domain', 'Book.java')).read()
    assert book.startswith('package org.acme.library.domain;')


def test_spring_bean_names_do_not_clash(tmp_path, write_xmi):
    """Classes named like the generated application's own controllers (User -> UserController...)."""
    import re
    model = write_xmi(''.join('<packagedElement xmi:type="uml:Class" xmi:id="%s" name="%s">'
                              '<ownedAttribute xmi:id="%s_name" name="name" type="String"/></packagedElement>'
                              % (name, name, name) for name in ('User', 'Auth', 'Health', 'AuditLog')),
                      name='Clashes')
    generator = Generator(model, framework='spring', output_dir=str(tmp_path / 'out'), frontend='none')
    generator.generate()
    beans = []
    for path in all_files(generator.destination):
        if path.endswith('.java') and '/main/' in path:
            text = open(os.path.join(generator.destination, path)).read()
            match = re.search(r'^@(?:RestController|Component|Service|Configuration)(?:\("([^"]+)"\))?', text, re.M)
            if match:
                name = os.path.basename(path)[:-5]
                beans.append(match.group(1) or name[:1].lower() + name[1:])
            elif re.search(r'interface \w+ extends JpaRepository', text):
                name = os.path.basename(path)[:-5]
                beans.append(name[:1].lower() + name[1:])
    assert 'userController' in beans and 'security.userController' in beans
    assert len(beans) == len(set(beans)), sorted(beans)


def test_fastapi_without_frontend(tmp_path):
    generator = Generator(LIBRARY_XMI, framework='fastapi', output_dir=str(tmp_path), frontend='none')
    generator.generate()
    files = all_files(generator.destination)
    assert not [f for f in files if f.startswith('frontend/')]
    assert 'StaticFiles' not in open(os.path.join(generator.destination, 'backend', 'app', 'main.py')).read()
    assert 'FROM node' not in open(os.path.join(generator.destination, 'Dockerfile')).read()


def test_frontend_options():
    assert Generator(LIBRARY_XMI, framework='fastapi').frontend == 'react'
    assert Generator(LIBRARY_XMI, framework='django').frontend is None
    assert Generator(LIBRARY_XMI, framework='django', frontend='none').frontend is None
    with pytest.raises(GeneratorError, match='does not support the "react" frontend'):
        Generator(LIBRARY_XMI, framework='django', frontend='react')


def test_jinja_templates_fail_on_undefined_variables(tmp_path):
    from uml2fmw.generator import Template
    template = tmp_path / 'broken.txt.j2'
    template.write_text('[[ missing.value ]]')
    with pytest.raises(Exception, match='missing'):
        Template(str(template), 'jinja2').render(project=None)


def test_regeneration_and_protection_of_existing_folders(tmp_path):
    generator, _ = generate(LIBRARY_XMI, 'django', tmp_path)
    extra = os.path.join(generator.destination, 'stale.txt')
    open(extra, 'w').close()
    generate(LIBRARY_XMI, 'django', tmp_path)  # previous generation: replaced
    assert not os.path.exists(extra)

    foreign = tmp_path / 'library'
    os.remove(str(foreign / MARKER_FILE))
    with pytest.raises(GeneratorError, match='not generated by uml2fmw'):
        generate(LIBRARY_XMI, 'django', tmp_path)
    Generator(LIBRARY_XMI, framework='django', output_dir=str(tmp_path), force=True).generate()


def test_unknown_framework():
    with pytest.raises(GeneratorError, match='Unknown framework'):
        Generator(LIBRARY_XMI, framework='rails')


# ------------------------------------------------------------------------ CLI
def test_cli(tmp_path, caplog):
    caplog.set_level('INFO')
    assert main([LIBRARY_XMI, '-f', 'django', '-o', str(tmp_path), '--compile', '--show-object', '-c']) == 0
    out = caplog.text
    assert 'All generated Python files compiled successfully.' in out
    assert 'Class "Book"' in out and 'class Book(models.Model):' in out
    assert not [f for f in all_files(tmp_path) if '__pycache__' in f]


def test_cli_fastapi(tmp_path, caplog):
    caplog.set_level('INFO')
    assert main([EA_XMI, '-f', 'fastapi', '--frontend', 'none', '-o', str(tmp_path), '--compile']) == 0
    assert 'Generating fastapi application.' in caplog.text
    assert os.path.exists(str(tmp_path / 'ea_model' / 'backend' / 'app' / 'routers' / 'product.py'))
    with pytest.raises(SystemExit):
        main([EA_XMI, '-f', 'fastapi', '--frontend', 'angular'])


def test_cli_spring(tmp_path):
    assert main([LIBRARY_XMI, '-f', 'spring', '--java-package', 'org.acme.lib', '-o', str(tmp_path)]) == 0
    assert os.path.exists(str(tmp_path / 'library' / 'backend' / 'src' / 'main' / 'java' / 'org' / 'acme' / 'lib'))
    assert main([LIBRARY_XMI, '-f', 'spring', '--java-package', 'Not.Valid', '-o', str(tmp_path / 'x')]) == 2


def test_cli_errors(tmp_path, capsys):
    assert main([XMI1, '-o', str(tmp_path)]) == 2
    assert main([str(tmp_path / 'missing.xmi'), '-o', str(tmp_path)]) == 2
    broken = tmp_path / 'broken.xmi'
    broken.write_text('<xmi:XMI')
    assert main([str(broken), '-o', str(tmp_path)]) == 2
    with pytest.raises(SystemExit):
        main([LIBRARY_XMI, '-f', 'rails'])


def test_module_entry_point_and_legacy_script(tmp_path):
    assert 'uml2fmw' in run(['-m', 'uml2fmw', '--version'], cwd=ROOT)
    script = os.path.join(ROOT, 'uml2fmw', 'uml2pyramid.py')
    output = run([script, '-o', '--compile', VP_XML], cwd=tmp_path)  # old options: -o = --show-object
    assert 'Class "Cliente"' in output
    assert os.path.exists(str(tmp_path / 'generated' / 'loja' / 'loja' / 'models' / 'all_models.py'))


# ---------------------------------------------------------------- integration
@pytest.mark.slow
@pytest.mark.skipif(not HAS_DJANGO, reason='Django is not installed')
@pytest.mark.parametrize('model', [EA_XMI, VP_XML, EDGE_XMI])
def test_generated_django_project_works(tmp_path, model):
    generator, _ = generate(model, 'django', tmp_path)
    project = generator.destination
    run(['manage.py', 'makemigrations', generator.project.package], cwd=project)
    run(['manage.py', 'check', '--fail-level', 'WARNING'], cwd=project)
    run(['manage.py', 'makemigrations', '--check', '--dry-run'], cwd=project)
    output = run(['manage.py', 'test', '--noinput'], cwd=project)
    assert 'OK' in output


@pytest.mark.slow
@pytest.mark.skipif(not HAS_PYRAMID_STACK, reason='Pyramid/SQLAlchemy/colanderalchemy are not installed')
@pytest.mark.parametrize('model', [VP_XML])
def test_generated_pyramid_project_works(tmp_path, model):
    generator, _ = generate(model, 'pyramid', tmp_path)
    output = run(['-m', 'pytest', '-q', '-p', 'no:cacheprovider'], cwd=generator.destination)
    assert ' passed' in output and 'failed' not in output


@pytest.mark.slow
@pytest.mark.skipif(not HAS_FASTAPI, reason='FastAPI/SQLAlchemy are not installed')
@pytest.mark.parametrize('model', [EA_XMI, VP_XML, EDGE_XMI])
def test_generated_fastapi_project_works(tmp_path, model):
    generator = Generator(model, framework='fastapi', output_dir=str(tmp_path), frontend='none')
    generator.generate()
    output = run(['-m', 'pytest', '-q', '-p', 'no:cacheprovider'], cwd=os.path.join(generator.destination, 'backend'))
    assert ' passed' in output and 'failed' not in output
