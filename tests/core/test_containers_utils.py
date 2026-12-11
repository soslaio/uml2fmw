# -*- coding: utf-8 -*-
from types import SimpleNamespace as Obj

import pytest

from uml2fmw.containers import DictBase, ListBase
from uml2fmw.models import parse_multiplicity
from uml2fmw.utils import (MAX_PACKAGE_LENGTH, check_package_name, humanize, identifier, package_name, parse_bool,
                           pascal_case, snake_case)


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


def test_long_package_names_are_shortened_without_the_words_that_say_nothing():
    name = package_name('Sistema de Anotação de Vocabulário de Inglês Diagrama UML')
    assert name == 'sistema_anotacao_vocabulario'
    assert package_name('Library') == 'library' and package_name('Order Management') == 'order_management'
    assert package_name('Uma Coisa Muito Mas Muito Longa Mesmo Sim Sim') == 'coisa_muito_mas_muito_longa'


def test_a_single_very_long_word_is_cut_and_the_suffix_counts_in_the_limit():
    assert package_name('x' * 80) == 'x' * MAX_PACKAGE_LENGTH
    reserved = package_name('email')
    assert reserved == 'email_app'
    assert len(package_name('2' + 'a' * 80)) <= MAX_PACKAGE_LENGTH


@pytest.mark.parametrize('name, reason', [
    ('Meu Projeto', 'lowercase'), ('2fast', 'lowercase'), ('', 'lowercase'), ('a' * 31, '31 characters'),
    ('class', 'keyword'), ('email', 'standard library'), ('django', 'generated applications')])
def test_check_package_name_says_why_a_name_is_rejected(name, reason):
    assert reason in check_package_name(name)


def test_check_package_name_accepts_valid_names():
    assert check_package_name('vocabulario') is None and check_package_name('a' * MAX_PACKAGE_LENGTH) is None
