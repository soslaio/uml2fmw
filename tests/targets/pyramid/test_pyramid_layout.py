# -*- coding: utf-8 -*-
"""The files of a generated Pyramid project."""

from support import VP_XML, all_files, generate_codes


def test_pyramid_security_files(tmp_path):
    generator, _ = generate_codes(VP_XML, 'pyramid', tmp_path)
    files = all_files(generator.destination)
    for expected in ('loja/security.py', 'loja/permissions.py', 'loja/views/auth.py', 'loja/scripts/users.py',
                     'loja/templates/login.jinja2', '.github/workflows/ci.yml'):
        assert expected in files, expected
