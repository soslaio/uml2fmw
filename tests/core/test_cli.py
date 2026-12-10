# -*- coding: utf-8 -*-
"""The command line: ``uml2fmw MODEL_FILE``, its options and its exit codes."""

import os
import sys

import pytest

from support import EA_XMI, LIBRARY_XMI, ROOT, XMI1, all_files, run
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
    assert 'selected: django' in caplog.text and not output.exists()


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


def test_cli_no_longer_offers_pyramid(tmp_path, capsys):
    output = tmp_path / 'out'
    with pytest.raises(SystemExit) as exit_info:
        main([LIBRARY_XMI, '-f', 'pyramid', '-o', str(output)])
    assert exit_info.value.code == 2
    assert 'invalid choice: \'pyramid\' (choose from django, fastapi, spring)' in capsys.readouterr().err
    assert not output.exists()


def test_module_entry_point():
    assert 'uml2fmw' in run([sys.executable, '-m', 'uml2fmw', '--version'], cwd=ROOT)


# ---------------------------------------------------------- Markdown models
TWO_DIAGRAMS = '''# Shop

```mermaid
---
title: Catalog
---
classDiagram
    class Item {
        +String name
    }
```

```mermaid
---
title: Orders
---
classDiagram
    class Order {
        +Date placed
    }
```
'''


@pytest.fixture
def two_diagrams(tmp_path):
    path = tmp_path / 'shop.md'
    path.write_text(TWO_DIAGRAMS, encoding='utf-8')
    return str(path)


def test_cli_help_mentions_markdown_and_diagram(capsys):
    with pytest.raises(SystemExit):
        main(['--help'])
    out = ' '.join(capsys.readouterr().out.split())  # the help is wrapped to the terminal width
    assert '--diagram N_OR_TITLE' in out and 'Markdown files with Mermaid class diagrams' in out
    assert 'Markdown file with a Mermaid class diagram (.md)' in out


@pytest.mark.parametrize('choice, model', [('1', 'item'), ('2', 'order'), ('Orders', 'order'), ('catalog', 'item')])
def test_cli_generates_the_chosen_diagram(tmp_path, caplog, two_diagrams, choice, model):
    caplog.set_level('INFO')
    out = tmp_path / 'out'
    assert main([two_diagrams, '-f', 'django', '-o', str(out), '--diagram', choice]) == 0
    project_name = 'catalog' if model == 'item' else 'orders'
    assert 'Mermaid class diagram model "%s"' % project_name.capitalize() in caplog.text
    models_file = out / project_name / project_name / 'models.py'
    assert ('class %s(models.Model)' % model.capitalize()) in models_file.read_text()


def test_cli_several_diagrams_without_a_choice_lists_them(tmp_path, caplog, two_diagrams):
    assert main([two_diagrams, '-f', 'django', '-o', str(tmp_path / 'out')]) == 2
    assert '2 class diagrams; choose one with --diagram' in caplog.text
    assert '1. Catalog (line 3)' in caplog.text and '2. Orders (line 13)' in caplog.text
    assert not (tmp_path / 'out').exists()


def test_cli_unknown_diagram(tmp_path, caplog, two_diagrams):
    assert main([two_diagrams, '-o', str(tmp_path / 'out'), '--diagram', '3']) == 2
    assert 'has no class diagram "3"' in caplog.text


def test_cli_rejects_diagram_with_an_xmi_model(tmp_path, caplog):
    assert main([LIBRARY_XMI, '-o', str(tmp_path), '--diagram', '1']) == 2
    assert '--diagram option only applies to Markdown' in caplog.text and 'read as XMI 2.x' in caplog.text
    assert not os.path.exists(str(tmp_path / 'library'))


def test_cli_unsupported_diagram_syntax_exits_with_the_line(tmp_path, caplog):
    path = tmp_path / 'bad.md'
    path.write_text('```mermaid\nclassDiagram\n  class A {\n    title\n  }\n```\n', encoding='utf-8')
    assert main([str(path), '-o', str(tmp_path / 'out')]) == 2
    assert '"bad.md", line 4: attribute "title" has no type' in caplog.text
