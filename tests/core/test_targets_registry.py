# -*- coding: utf-8 -*-
"""The registry of generation targets (uml2fmw.targets) and the consistency checks it applies."""

import os

import pytest

from uml2fmw.targets import TARGETS, build_registry, declared_options, frameworks, frontends
from uml2fmw.targets.base import FRAMEWORK, FRONTEND, Option, Target


def context(project, **options):
    return {}


def framework(name='api', **kwargs):
    return Target(name, FRAMEWORK, context, '/scaffold', **kwargs)


def frontend(name='ui', **kwargs):
    return Target(name, FRONTEND, context, '/scaffold', **kwargs)


def test_registered_targets():
    assert [t.name for t in frameworks()] == ['django', 'fastapi', 'pyramid', 'spring']
    assert [t.name for t in frontends()] == ['react']
    assert TARGETS['fastapi'].frontends == TARGETS['spring'].frontends == ('react',)
    assert TARGETS['fastapi'].default_frontend == TARGETS['spring'].default_frontend == 'react'
    assert TARGETS['django'].frontends == TARGETS['pyramid'].frontends == ()
    assert TARGETS['react'].frontend_folder == 'frontend'


def test_every_target_has_a_scaffold_folder():
    for target in TARGETS.values():
        assert os.path.isdir(target.scaffold), target.name


def test_options_are_declared_by_the_target_they_concern():
    declared = {(t.name, o.flag, o.dest) for t in TARGETS.values() for o in t.options}
    assert declared == {('spring', '--java-package', 'java_package')}


def test_declared_options_keeps_only_the_options_of_the_target():
    options = {'java_package': 'org.acme', 'other': 1}
    assert declared_options(TARGETS['spring'], options) == {'java_package': 'org.acme'}
    assert declared_options(TARGETS['django'], options) == {}
    assert declared_options(TARGETS['spring'], None) == {}


def test_a_registry_is_a_dict_by_name():
    registry = build_registry([framework(frontends=('ui',), default_frontend='ui'), frontend()])
    assert sorted(registry) == ['api', 'ui']


def test_duplicate_target_name():
    with pytest.raises(ValueError, match='Duplicate target "api"'):
        build_registry([framework(), framework()])


def test_unknown_frontend():
    with pytest.raises(ValueError, match='unknown frontend "angular"'):
        build_registry([framework(frontends=('angular',))])


def test_a_framework_is_not_a_frontend():
    with pytest.raises(ValueError, match='"web", which is not a frontend'):
        build_registry([framework(frontends=('web',)), framework('web')])


def test_duplicate_option_flag():
    first = Option('--package', 'first_package', help='.')
    second = Option('--package', 'second_package', help='.')
    with pytest.raises(ValueError, match='flag "--package" of "b" is also declared by "a"'):
        build_registry([framework('a', options=(first,)), framework('b', options=(second,))])


def test_duplicate_option_name():
    first = Option('--first', 'package', help='.')
    second = Option('--second', 'package', help='.')
    with pytest.raises(ValueError, match='name "package" of "b" is also declared by "a"'):
        build_registry([framework('a', options=(first,)), framework('b', options=(second,))])


@pytest.mark.parametrize('kwargs, message', [
    ({'kind': 'plugin'}, 'invalid kind'),
    ({'kind': FRONTEND, 'frontends': ('x',)}, 'cannot accept frontends'),
    ({'kind': FRAMEWORK, 'folder': 'frontend'}, 'only frontends have a folder'),
    ({'kind': FRAMEWORK, 'frontends': ('ui',), 'default_frontend': 'web'}, 'default frontend "web"'),
])
def test_invalid_target(kwargs, message):
    arguments = dict(name='x', context=context, scaffold='/scaffold')
    arguments.update(kwargs)
    with pytest.raises(ValueError, match=message):
        Target(**arguments)


@pytest.mark.parametrize('flag, dest', [('java-package', 'java_package'), ('--', 'java_package'),
                                        ('--java-package', 'java-package'), ('--java-package', 'class')])
def test_invalid_option(flag, dest):
    with pytest.raises(ValueError, match='Invalid option'):
        Option(flag, dest, help='.')
