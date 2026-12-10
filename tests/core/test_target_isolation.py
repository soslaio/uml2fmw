# -*- coding: utf-8 -*-
"""Each target is self-contained: its code never imports another target, and the folders match the registry."""

import ast
import os

import pytest

from support import ROOT
from uml2fmw.targets import TARGETS

TARGETS_DIR = os.path.join(ROOT, 'uml2fmw', 'targets')
#: Modules of ``uml2fmw.targets`` every target may use.
SHARED = {'base'}


def target_folders():
    return sorted(name for name in os.listdir(TARGETS_DIR)
                  if os.path.isfile(os.path.join(TARGETS_DIR, name, '__init__.py')))


def python_files(folder):
    """The Python files of a target; its scaffold holds templates of the generated application, not code."""
    for root, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs if d not in ('scaffold', '__pycache__')]
        for name in files:
            if name.endswith('.py'):
                yield os.path.join(root, name)


def imported_targets(source, package):
    """Targets (other than the shared modules) imported by ``source``, a module of the dotted ``package``."""
    found = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            candidates = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base = package.split('.')[:len(package.split('.')) - node.level + 1]
                module = '.'.join(base + ([node.module] if node.module else []))
            else:
                module = node.module or ''
            candidates = [module] + ['%s.%s' % (module, alias.name) for alias in node.names]
        else:
            continue
        for candidate in candidates:
            parts = candidate.split('.')
            if parts[:2] == ['uml2fmw', 'targets'] and len(parts) > 2 and parts[2] not in SHARED:
                found.add(parts[2])
    return found


def test_folders_match_the_registry():
    assert target_folders() == sorted(TARGETS)


@pytest.mark.parametrize('name', target_folders())
def test_no_target_imports_another(name):
    folder = os.path.join(TARGETS_DIR, name)
    for path in python_files(folder):
        package = '.'.join(['uml2fmw', 'targets'] + os.path.relpath(os.path.dirname(path), TARGETS_DIR).split(os.sep))
        with open(path, encoding='utf-8') as stream:
            others = imported_targets(stream.read(), package) - {name}
        assert not others, '%s imports the target(s) %s' % (os.path.relpath(path, ROOT), ', '.join(sorted(others)))


@pytest.mark.parametrize('source, expected', [
    ('from uml2fmw.targets.django import x', {'django'}),
    ('from uml2fmw.targets.django.context import x', {'django'}),
    ('import uml2fmw.targets.spring', {'spring'}),
    ('from ..django import x', {'django'}),
    ('from ..django.context import x', {'django'}),
    ('from .. import django', {'django'}),
    ('from ...targets.fastapi import x', {'fastapi'}),
    ('from .context import x', {'own'}),
    ('from ..base import Target', set()),
    ('from .. import base', set()),
    ('from ...mapping.schema import x', set()),
    ('from ...utils import x', set()),
    ('import os', set()),
])
def test_the_checker_finds_cross_target_imports(source, expected):
    assert imported_targets(source, 'uml2fmw.targets.own') == expected
