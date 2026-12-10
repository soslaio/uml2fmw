# -*- coding: utf-8 -*-
"""The operations of a class in the UML model: signatures, order and how ``--show-object`` lists them."""

from support import cls
from uml2fmw.containers import ListBase
from uml2fmw.models import MANY, Operation, Operations, Parameter


def late_fee():
    return Operation('op1', 'lateFee', ListBase([Parameter('days', 'Integer')]),
                     Parameter(attr_type='Real', direction='return'))


def test_signature_shows_parameters_and_return_type():
    assert late_fee().signature == 'lateFee(days: Integer): Real'
    assert str(late_fee()) == 'Operation lateFee(days: Integer): Real'


def test_signature_without_return_type_or_parameter_types():
    assert Operation('op', 'validate').signature == 'validate()'
    deposit = Operation('op', 'deposit', ListBase([Parameter('amount')]), Parameter(attr_type='bool'))
    assert deposit.signature == 'deposit(amount: ?): bool'


def test_many_valued_parameters_are_marked():
    books = Parameter('books', 'Book', type_kind='class', lower=0, upper=MANY)
    assert books.is_many and books.signature == 'Book[*]'
    assert Operation('op', 'add', ListBase([books])).signature == 'add(books: Book[*])'


def test_classifiers_are_listed():
    assert str(Operation('op', 'nextCode', is_static=True, return_type=Parameter(attr_type='String'))) == \
        'Operation nextCode(): String static'
    assert str(Operation('op', 'validate', is_abstract=True)) == 'Operation validate() abstract'


def test_operations_keep_the_declaration_order():
    operations = Operations([Operation('a', 'price'), Operation('b', 'price', ListBase([Parameter('c', 'String')]))])
    assert [o.signature for o in operations] == ['price()', 'price(c: String)']
    assert operations.find('name', 'price').id == 'a'


def test_class_has_operations_and_lists_them():
    plain = cls('Book')
    assert not plain.operations and str(plain) == 'Class "Book"'
    loan = cls('Loan', operations=Operations([late_fee()]))
    assert loan.operations.find('name', 'lateFee') is not None
    assert str(loan) == 'Class "Loan"\n  Operation lateFee(days: Integer): Real'
