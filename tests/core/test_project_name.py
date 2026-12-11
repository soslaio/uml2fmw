# -*- coding: utf-8 -*-
"""The name of the generated project: chosen on the command line or in the model, validated, and short."""

import os

import pytest

from support import EA_XMI, LIBRARY_XMI, generate
from uml2fmw.models import TaggedValue
from uml2fmw.generator import Generator, GeneratorError

LONG_TITLE = 'Sistema de Anotação de Vocabulário de Inglês Diagrama UML'


def markdown(tmp_path, title=LONG_TITLE, package=None):
    text = '# %s\n\n```mermaid\nclassDiagram\n    class Word {\n        +String text\n    }\n```\n' % title
    if package:
        text += '\n```yaml uml2fmw\npackage: %s\n```\n' % package
    path = tmp_path / 'model.md'
    path.write_text(text, encoding='utf-8')
    return str(path)


def test_the_derived_name_is_short(tmp_path):
    generator = Generator(markdown(tmp_path), output_dir=str(tmp_path / 'out'))
    assert generator.project.package == 'sistema_anotacao_vocabulario'
    assert generator.destination.endswith(os.path.join('out', 'sistema_anotacao_vocabulario'))


def test_a_short_model_name_keeps_its_package(tmp_path):
    assert Generator(LIBRARY_XMI, output_dir=str(tmp_path)).project.package == 'library'


def test_the_name_given_names_the_folder_and_the_package(tmp_path):
    generator = generate(markdown(tmp_path), 'django', tmp_path / 'out', name='vocabulario')
    assert generator.destination.endswith(os.path.join('out', 'vocabulario'))
    assert os.path.isdir(os.path.join(generator.destination, 'vocabulario'))
    assert not os.path.exists(os.path.join(str(tmp_path / 'out'), 'sistema_anotacao_vocabulario'))


def test_the_package_of_a_markdown_model(tmp_path):
    generator = Generator(markdown(tmp_path, package='vocabulario'), output_dir=str(tmp_path))
    assert generator.project.package == 'vocabulario'


def test_the_package_tagged_value_of_an_xmi_model(tmp_path, monkeypatch):
    from uml2fmw.models import project as project_module
    original = project_module.Project.from_file

    def with_package(path, diagram=None):
        project = original(path, diagram=diagram)
        project.tagged_values.add(TaggedValue('package', 'biblioteca'))
        return project
    monkeypatch.setattr(project_module.Project, 'from_file', staticmethod(with_package))
    assert Generator(EA_XMI, output_dir=str(tmp_path)).project.package == 'biblioteca'


def test_the_command_line_name_wins_over_the_model(tmp_path):
    generator = Generator(markdown(tmp_path, package='vocabulario'), output_dir=str(tmp_path), name='english')
    assert generator.project.package == 'english'


@pytest.mark.parametrize('name, reason', [('a' * 31, '31 characters'), ('Meu Projeto', 'lowercase'),
                                          ('2fast', 'lowercase'), ('class', 'keyword'), ('email', 'standard library')])
def test_an_invalid_name_is_rejected_before_writing_anything(tmp_path, name, reason):
    out = tmp_path / 'out'
    with pytest.raises(GeneratorError) as error:
        Generator(LIBRARY_XMI, output_dir=str(out), name=name)
    assert reason in str(error.value) and name in str(error.value)
    assert not out.exists()


def test_an_invalid_package_in_the_model_is_rejected_with_its_origin(tmp_path):
    with pytest.raises(GeneratorError) as error:
        Generator(markdown(tmp_path, package='Meu Projeto'), output_dir=str(tmp_path))
    assert '"package" of the model' in str(error.value) and 'Meu Projeto' in str(error.value)
