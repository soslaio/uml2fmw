# -*- coding: utf-8 -*-
"""The files of a generated Django project."""

import os

from support import LIBRARY_XMI, MIGRATIONS_MD, OPERATIONS_MD, all_files, generate_codes


def test_django_layout(tmp_path):
    generator, _ = generate_codes(LIBRARY_XMI, 'django', tmp_path)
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


def test_django_security_files(tmp_path):
    generator, _ = generate_codes(LIBRARY_XMI, 'django', tmp_path)
    files = all_files(generator.destination)
    for expected in ('audit/models.py', 'audit/migrations/0001_initial.py', 'library/roles.py', 'library/security.py',
                     'library/management/commands/ensure_admin.py', 'templates/registration/login.html',
                     'config/security.py', '.github/workflows/ci.yml'):
        assert expected in files, expected


def test_django_operations_are_not_implemented_methods(tmp_path, caplog):
    generator, codes = generate_codes(OPERATIONS_MD, 'django', tmp_path)
    models = codes[os.path.join(generator.destination, 'operations', 'models.py')]
    compile(models, 'models.py', 'exec')
    header = models.split('class ')[0]
    assert 'import datetime\n' in header and 'import typing\n' in header
    assert "    def late_fee(self, days: int) -> float:\n        raise NotImplementedError('Loan.late_fee is not " \
           "implemented yet')\n" in models
    assert "def renew(self, who: 'Member', state: 'Status', until: datetime.date, notes: list[str]) -> bool:" in models
    assert "    @staticmethod\n    def next_code() -> str:\n" in models
    assert "def validate(self) -> None:" in models and "def is_active(self) -> bool:" in models
    assert "def describe(self, item: typing.Any, amount: typing.Any) -> None:" in models
    assert models.count('def price(') == 1 and 'def price(self) -> float:' in models
    for skipped in ('def save(', 'def to_string(', 'def get_name(', 'def toString('):
        assert skipped not in models
    assert 'Operation "Loan.save" is not generated' in caplog.text
    assert 'Operation "Loan.price" is not generated' in caplog.text
    assert 'Operation "Member.getName"' not in caplog.text
    assert 'Gadget' in caplog.text


def test_django_operations_do_not_change_the_application(tmp_path):
    from uml2fmw.readers import load_project
    plain = open(OPERATIONS_MD, encoding='utf-8').read()
    for line in plain.splitlines():
        if line.startswith('        +') and '(' in line:
            plain = plain.replace(line + '\n', '')
    stripped = tmp_path / 'plain.md'
    stripped.write_text(plain, encoding='utf-8')
    assert not any(c.operations for c in load_project(str(stripped)).classes)
    with_methods, _ = generate_codes(OPERATIONS_MD, 'django', tmp_path / 'with')
    without, _ = generate_codes(str(stripped), 'django', tmp_path / 'without')
    # The marker has the path of the model, the README the warnings and the settings a random secret key.
    ignored = ('.uml2fmw', 'README.md', os.path.join('config', 'settings.py'))
    different = [f for f in all_files(with_methods.destination) if f not in ignored
                 and open(os.path.join(with_methods.destination, f), 'rb').read() !=
                 open(os.path.join(without.destination, f), 'rb').read()]
    assert different == [os.path.join('operations', 'models.py')]
    readme = open(os.path.join(with_methods.destination, 'README.md'), encoding='utf-8').read()
    assert 'Operation "Loan.save" is not generated' in readme


def test_django_models_write_their_meta_so_that_nothing_is_copied_from_an_abstract_parent(tmp_path):
    generator, codes = generate_codes(MIGRATIONS_MD, 'django', tmp_path)
    models = codes[os.path.join(generator.destination, 'hard_cases', 'models.py')]

    def body(name):
        return models.split('class %s(' % name)[1].split('\n\n\nclass ')[0]

    # Ordering of the abstract parent, but not its name.
    assert "    class Meta:\n        ordering = ['note']" in body('Task') and 'verbose_name' not in body('Task')
    # Own name, and the ordering of the abstract parent that the class would lose with a Meta of its own.
    assert "ordering = ['note']\n        verbose_name = 'ledger account'" in body('Account')
    # A concrete child of an abstract class always has a Meta, even without options.
    assert '    class Meta:\n        pass' in body('Receipt')
    # Concrete parent: its ordering is written in the child; classes with nothing to say have no Meta.
    assert "ordering = ['name']" in body('Employee') and 'class Meta' not in body('Tag')
    assert "ordering = ['note']" in body('Auditable') and 'abstract = True' in body('Auditable')
