# -*- coding: utf-8 -*-
from types import SimpleNamespace as Obj

import pytest

from uml2fmw.containers import DictBase, ListBase
from uml2fmw.models import parse_multiplicity
from uml2fmw.utils import humanize, identifier, package_name, parse_bool, pascal_case, snake_case


def test_dict_base_iterates_over_values_and_filters():
    items = DictBase([Obj(id='a', flag=True, n=1), Obj(id='b', flag=False, n=2), Obj(id='c', flag=True, n=1)])
    assert [i.id for i in items] == ['a', 'b', 'c']
    assert items.keys() == ['a', 'b', 'c']
    assert items['b'].n == 2 and 'c' in items and len(items) == 3
    assert [i.id for i in items.filter('flag')] == ['a', 'c']
    assert [i.id for i in items.filter('n', 1)] == ['a', 'c']
    assert isinstance(items.filter('flag'), DictBase)
    assert items.find('n', 2).id == 'b'
    assert items.find('n', 3) is None
    items.remove('a')
    assert items.keys() == ['b', 'c']
    assert not DictBase()


def test_dict_base_copies_other_collections():
    original = DictBase([Obj(id='a')])
    copy = DictBase(original)
    copy.add(Obj(id='b'))
    assert original.keys() == ['a'] and copy.keys() == ['a', 'b']


def test_list_base():
    items = ListBase([Obj(name='x'), Obj(name='y')])
    assert items.find('name', 'y').name == 'y'
    assert items.find('name', 'z') is None
    assert len(items.filter('name', 'x')) == 1


@pytest.mark.parametrize('text, expected', [
    ('firstName', 'first_name'), ('HTTPServer', 'http_server'), ('Data de Nascimento', 'data_de_nascimento'),
    ('endereço', 'endereco'), ('already_snake', 'already_snake'), ('  ', ''),
])
def test_snake_case(text, expected):
    assert snake_case(text) == expected


def test_names():
    assert pascal_case('order item') == 'OrderItem'
    assert identifier('class') == 'class_'
    assert identifier('1st') == '_1st'
    assert humanize('firstName') == 'First name'
    assert package_name('My Project') == 'my_project'
    assert package_name('email') == 'email_app'   # would shadow the standard library
    assert package_name('config') == 'config_app'  # name of the Django settings package


@pytest.mark.parametrize('text, expected', [
    ('1', (1, 1)), ('0..1', (0, 1)), ('*', (0, None)), ('1..*', (1, None)), ('0..n', (0, None)),
    ('2..5', (2, 5)), (None, (1, 1)), ('', (1, 1)), ('garbage', (1, 1)),
])
def test_parse_multiplicity(text, expected):
    assert parse_multiplicity(text) == expected


def test_parse_bool():
    assert parse_bool('True') is True and parse_bool('false') is False and parse_bool('maybe') is None
