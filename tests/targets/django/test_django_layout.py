# -*- coding: utf-8 -*-
"""The files of a generated Django project."""

import os

from support import LIBRARY_XMI, all_files, generate_codes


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
