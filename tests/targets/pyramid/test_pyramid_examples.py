# -*- coding: utf-8 -*-
"""Generated Pyramid projects work: their tests pass."""

import sys

import pytest

from support import EXAMPLES, HAS_PYRAMID, VP_XML, generate, generate_codes, run, slow


@slow
@pytest.mark.skipif(not HAS_PYRAMID, reason='Pyramid/SQLAlchemy/colanderalchemy are not installed')
@pytest.mark.parametrize('example', EXAMPLES)
def test_pyramid(tmp_path, example):
    generator = generate(example, 'pyramid', tmp_path)
    output = run([sys.executable, '-m', 'pytest', '-q', '-p', 'no:cacheprovider'], cwd=generator.destination)
    assert ' passed' in output and 'failed' not in output


@pytest.mark.slow
@pytest.mark.skipif(not HAS_PYRAMID, reason='Pyramid/SQLAlchemy/colanderalchemy are not installed')
@pytest.mark.parametrize('model', [VP_XML])
def test_generated_pyramid_project_works(tmp_path, model):
    generator, _ = generate_codes(model, 'pyramid', tmp_path)
    output = run([sys.executable, '-m', 'pytest', '-q', '-p', 'no:cacheprovider'], cwd=generator.destination)
    assert ' passed' in output and 'failed' not in output
