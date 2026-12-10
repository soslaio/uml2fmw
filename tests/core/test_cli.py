# -*- coding: utf-8 -*-
"""The command line: ``uml2fmw MODEL_FILE``, its options and its exit codes."""

import os
import sys

import pytest

from support import EA_XMI, LIBRARY_XMI, ROOT, VP_XML, XMI1, all_files, run
from uml2fmw.cli import main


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


def test_cli_help_groups_the_options_of_each_target():
    from uml2fmw.cli import build_parser
    before, _, spring = build_parser().format_help().partition('spring options:')
    general = before.partition('\noptions:')[2]  # the usage line at the top lists every option
    assert '--output' in general and '--java-package' not in general and '--java-package PACKAGE' in spring
    assert 'Only for --framework spring.' in spring


def test_cli_rejects_the_options_of_another_target(tmp_path, caplog):
    output = tmp_path / 'out'
    assert main([LIBRARY_XMI, '-f', 'django', '--java-package', 'org.acme', '-o', str(output)]) == 2
    assert '--java-package only applies to the spring framework' in caplog.text
    assert not output.exists()
    caplog.clear()
    assert main([LIBRARY_XMI, '-f', 'fastapi', '--java-package', 'org.acme', '-o', str(output)]) == 2
    assert not output.exists()
    caplog.clear()
    assert main([LIBRARY_XMI, '--java-package', 'org.acme', '-o', str(output)]) == 2  # the default framework
    assert 'selected: pyramid' in caplog.text and not output.exists()


def test_cli_reports_invalid_option_values(tmp_path, caplog):
    assert main([LIBRARY_XMI, '-f', 'spring', '--java-package', 'Not.Valid', '-o', str(tmp_path)]) == 2
    assert 'lowercase names separated by dots' in caplog.text


def test_cli_errors(tmp_path, capsys):
    assert main([XMI1, '-o', str(tmp_path)]) == 2
    assert main([str(tmp_path / 'missing.xmi'), '-o', str(tmp_path)]) == 2
    broken = tmp_path / 'broken.xmi'
    broken.write_text('<xmi:XMI')
    assert main([str(broken), '-o', str(tmp_path)]) == 2
    with pytest.raises(SystemExit):
        main([LIBRARY_XMI, '-f', 'rails'])


def test_module_entry_point_and_legacy_script(tmp_path):
    assert 'uml2fmw' in run([sys.executable, '-m', 'uml2fmw', '--version'], cwd=ROOT)
    script = os.path.join(ROOT, 'uml2fmw', 'uml2pyramid.py')
    output = run([sys.executable, script, '-o', '--compile', VP_XML], cwd=tmp_path)  # old options: -o = --show-object
    assert 'Class "Cliente"' in output
    assert os.path.exists(str(tmp_path / 'generated' / 'loja' / 'loja' / 'models' / 'all_models.py'))
