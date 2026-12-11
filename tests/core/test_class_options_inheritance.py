# -*- coding: utf-8 -*-
"""How the ordering and the names of a class reach its subclasses (the same in every framework)."""

import pytest

from support import MIGRATIONS_MD
from uml2fmw.mapping.api import ApiSchema
from uml2fmw.readers import load_project


@pytest.fixture(scope='module')
def models():
    return dict((m.name, m) for m in ApiSchema(load_project(MIGRATIONS_MD)).models)


def test_ordering_is_inherited_from_an_abstract_parent(models):
    assert models['Task'].ordering_names == ['note']


def test_a_child_with_options_of_its_own_keeps_the_ordering_of_its_parent(models):
    assert models['Account'].meta('ordering') is None and models['Account'].meta('verbose_name') == 'ledger account'
    assert models['Account'].ordering_names == ['note']


def test_ordering_is_inherited_from_a_concrete_parent(models):
    assert models['Employee'].ordering_names == ['name']


def test_own_ordering_wins(models):
    assert models['Manager'].ordering_names == ['-level']


def test_no_ordering_anywhere(models):
    assert models['Tag'].ordering_names == []


def test_the_list_endpoint_follows_the_same_rule(models):
    assert [(f.name, descending) for f, descending in models['Task'].ordering_fields] == [('note', False)]
    assert [(f.name, descending) for f, descending in models['Employee'].ordering_fields] == [('name', False)]
