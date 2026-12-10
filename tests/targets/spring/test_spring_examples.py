# -*- coding: utf-8 -*-
"""Generated Spring Boot backends work: their tests with H2 and with PostgreSQL."""

import os

import pytest

from support import EXAMPLES, HAS_JAVA, database_name, generate, run_spring_tests, slow


@slow
@pytest.mark.skipif(not HAS_JAVA, reason='Java is not installed')
@pytest.mark.parametrize('example', EXAMPLES)
def test_spring(tmp_path, example):
    generator = generate(example, 'spring', tmp_path, frontend='none')
    run_spring_tests(os.path.join(generator.destination, 'backend'))


@slow
@pytest.mark.skipif(not HAS_JAVA, reason='Java is not installed')
@pytest.mark.parametrize('example', EXAMPLES)
def test_spring_postgresql(tmp_path, example, postgres):
    database = postgres(database_name('spring', example))
    generator = generate(example, 'spring', tmp_path, frontend='none')
    run_spring_tests(os.path.join(generator.destination, 'backend'), env=database.spring_env)
