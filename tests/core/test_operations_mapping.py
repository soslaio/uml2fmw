# -*- coding: utf-8 -*-
"""Which operations become methods of the models, their names and types (uml2fmw.mapping.operations)."""

import pytest

from support import MANY, Enumeration, EnumerationLiteral, Generalization, assoc, attr, cls, end, project
from uml2fmw.containers import ListBase
from uml2fmw.mapping.operations import java_method_name, python_method_name
from uml2fmw.mapping.schema import Schema
from uml2fmw.models import Operation, Operations, Parameter


def param(name, type_name=None, kind=None, type_id=None, upper=1, lower=None):
    return Parameter(name, type_name, type_id=type_id, type_kind=kind, upper=upper,
                     lower=(0 if upper is MANY else 1) if lower is None else lower)


def op(name, *parameters, returns=None, **kwargs):
    return_type = Parameter('return', returns, direction='return') if isinstance(returns, str) else returns
    return Operation(name, name, ListBase(parameters), return_type, **kwargs)


def klass(name, *operations, attributes=(), **kwargs):
    return cls(name, *attributes, operations=Operations(operations), **kwargs)


def build(*classes, **kwargs):
    return Schema(project(classes, **kwargs))


def methods(schema, name):
    return next(m for m in schema.models if m.name == name).methods


def names(schema, name):
    return [m.name for m in methods(schema, name)]


# ----------------------------------------------------------------- names
@pytest.mark.parametrize('name, python, java', [
    ('lateFee', 'late_fee', 'lateFee'), ('late_fee', 'late_fee', 'lateFee'), ('LateFee', 'late_fee', 'lateFee'),
    ('class', 'class_', 'class_'), ('2nd', 'm_2nd', 'm2nd'), ('Preço Total', 'preco_total', 'precoTotal'),
    ('self', 'self_', 'self'),
])
def test_method_names_follow_each_language(name, python, java):
    assert python_method_name(name) == python and java_method_name(name) == java


@pytest.mark.parametrize('name', ['', '___', '+'])
def test_names_without_letters_or_digits_are_empty(name):
    assert python_method_name(name) == '' and java_method_name(name) == ''


# ------------------------------------------------------------------ kept
def test_kept_operation_has_names_arguments_and_return_type():
    schema = build(klass('Loan', op('lateFee', param('daysLate', 'Integer'), returns='Real', documentation='Fee.')))
    [method] = methods(schema, 'Loan')
    assert (method.name, method.java_name, method.documentation) == ('late_fee', 'lateFee', 'Fee.')
    [argument] = method.arguments
    assert (argument.name, argument.java_name) == ('days_late', 'daysLate')
    assert (argument.type.kind, argument.type.field_class) == ('field', 'IntegerField')
    assert (method.returns.kind, method.returns.field_class) == ('field', 'FloatField')
    assert not schema.warnings


def test_no_return_type_and_void_are_the_same():
    schema = build(klass('A', op('a'), op('b', returns='void'), op('c', returns='None'), op('d', returns='int')))
    assert [m.returns is None for m in methods(schema, 'A')] == [True, True, True, False]


def test_static_operations_stay_static_and_abstract_ones_are_kept():
    schema = build(klass('A', op('nextCode', is_static=True), op('validate', is_abstract=True)))
    assert [(m.name, m.is_static) for m in methods(schema, 'A')] == [('next_code', True), ('validate', False)]


def test_operations_do_not_change_the_fields():
    plain = build(klass('A', attributes=[attr('title')]))
    with_methods = build(klass('A', op('show'), attributes=[attr('title')]))
    assert [f.name for f in plain.models[0].fields] == [f.name for f in with_methods.models[0].fields]


# ----------------------------------------------------------------- types
def test_parameter_types_are_classes_enumerations_and_primitives():
    status = Enumeration('status', 'LoanStatus', [EnumerationLiteral('l1', 'OPEN')])
    schema = build(
        klass('Member'),
        klass('Loan', op('renew', param('who', 'Member', 'class', 'Member'),
                         param('state', 'LoanStatus', 'enumeration', 'status'),
                         param('by_name', 'Member'), param('by_enum', 'LoanStatus'), param('when', 'DateTime'),
                         param('data', 'Blob', 'datatype', 'Blob'))),
        enumerations=[status])
    who, state, by_name, by_enum, when, data = methods(schema, 'Loan')[0].arguments
    assert (who.type.kind, who.type.entity.name) == ('model', 'Member')
    assert (state.type.kind, state.type.choices.name) == ('choices', 'LoanStatus')
    assert (by_name.type.kind, by_name.type.entity.name) == ('model', 'Member')
    assert (by_enum.type.kind, by_enum.type.choices.name) == ('choices', 'LoanStatus')
    assert (when.type.kind, when.type.field_class) == ('field', 'DateTimeField')
    assert (data.type.kind, data.type.field_class) == ('field', 'JSONField')


def test_many_valued_parameters_and_return_values():
    schema = build(klass('A', op('add', param('tags', 'String', upper=MANY),
                                 returns=param('r', 'Integer', upper=MANY))))
    [method] = methods(schema, 'A')
    assert method.arguments[0].type.many and method.returns.many


def test_missing_type_is_the_general_type_without_a_warning():
    schema = build(klass('A', op('deposit', param('amount'))))
    assert methods(schema, 'A')[0].arguments[0].type.kind == 'any' and not schema.warnings


def test_unknown_types_are_the_general_type_with_a_warning():
    schema = build(klass('A', op('pay', param('price', 'Gadget'), returns='Receipt')))
    [method] = methods(schema, 'A')
    assert method.arguments[0].type.kind == 'any' and method.returns.kind == 'any'
    assert len(schema.warnings) == 2
    assert 'A.pay' in schema.warnings[0] and '"Gadget"' in schema.warnings[0] and '"Receipt"' in schema.warnings[1]


def test_parameter_names_are_valid_and_unique():
    schema = build(klass('A', op('f', param('class'), param('self'), param('x'), param('X'), param(''))))
    arguments = methods(schema, 'A')[0].arguments
    assert [a.name for a in arguments] == ['class_', 'self_', 'x', 'x_2', 'arg5']
    assert [a.java_name for a in arguments] == ['class_', 'self', 'x', 'x2', 'arg5']


# --------------------------------------------------------------- skipped
@pytest.mark.parametrize('name, reason', [
    ('save', 'method of the model classes of the framework'), ('delete', 'framework'), ('full_clean', 'framework'),
    ('getAbsoluteUrl', 'framework'), ('getStatusDisplay', 'framework'), ('getNextByCreated', 'framework'),
    ('toString', 'every Java object has'), ('hashCode', 'Java object'), ('equals', 'Java object'),
    ('primaryKey', 'Java object'), ('__init__', 'special method'), ('+', 'cannot be the name'),
])
def test_names_the_frameworks_define_are_skipped_with_a_warning(name, reason):
    schema = build(klass('A', op(name), op('kept')))
    assert names(schema, 'A') == ['kept']
    assert len(schema.warnings) == 1 and 'A.%s' % name in schema.warnings[0] and reason in schema.warnings[0]


def test_a_field_name_is_never_taken_by_a_method():
    schema = build(
        klass('Author'),
        klass('Book', op('title'), op('author'), op('author_id'), op('tags'), op('kept'),
              attributes=[attr('title'), attr('tags')]),
        associations=[assoc('a', end('Book', 'books', lower=0, upper=MANY), end('Author', 'author'))])
    assert names(schema, 'Book') == ['kept']
    assert all('field with that name' in w for w in schema.warnings) and len(schema.warnings) == 4


def test_reverse_accessors_are_not_taken_by_methods():
    named = build(klass('Author', op('books'), op('kept')), klass('Book'),
                  associations=[assoc('a', end('Book', 'books', lower=0, upper=MANY), end('Author', 'author'))])
    assert names(named, 'Author') == ['kept']
    default = build(klass('Author', op('book'), op('book_set'), op('kept')), klass('Book'),
                    associations=[assoc('a', end('Book', lower=0, upper=MANY), end('Author', 'author'))])
    assert names(default, 'Author') == ['kept']


def test_accessors_the_generator_writes_are_skipped_without_a_warning(caplog):
    schema = build(klass('Book', op('getTitle'), op('setTitle', param('title', 'String')), op('getId'),
                         op('setID', param('id')), op('getPublishedAt'), op('getUnknown'),
                         attributes=[attr('title'), attr('published_at')]))
    assert names(schema, 'Book') == ['get_unknown']
    assert not schema.warnings


def test_overloads_keep_the_first_operation():
    schema = build(klass('A', op('price', returns='Real'), op('price', param('currency', 'String'), returns='Real'),
                         op('Price'), op('other')))
    assert names(schema, 'A') == ['price', 'other']
    assert len(schema.warnings) == 2 and 'overloads' in schema.warnings[0]
    assert methods(schema, 'A')[0].arguments == []


def test_names_that_become_the_same_java_name_are_overloads_too():
    schema = build(klass('A', op('late_fee'), op('lateFee')))
    assert names(schema, 'A') == ['late_fee'] and len(schema.warnings) == 1


# ------------------------------------------------------------ inheritance
def test_child_class_may_redefine_a_method_with_the_same_signature():
    schema = build(klass('Shape', op('area', returns='Real')), klass('Circle', op('area', returns='Real')),
                   generalizations=[Generalization('g', 'Shape', 'Circle')])
    assert names(schema, 'Shape') == ['area'] and names(schema, 'Circle') == ['area']
    assert not schema.warnings


def test_child_class_with_another_signature_is_skipped_with_a_warning():
    schema = build(klass('Shape', op('area', returns='Real')),
                   klass('Circle', op('area', returns='String'), op('perimeter', returns='Real')),
                   klass('Square', op('area', param('unit', 'String'), returns='Real')),
                   generalizations=[Generalization('g', 'Shape', 'Circle'), Generalization('h', 'Shape', 'Square')])
    assert names(schema, 'Circle') == ['perimeter'] and names(schema, 'Square') == []
    assert len(schema.warnings) == 2 and 'redefines a method of a parent class' in schema.warnings[0]


def test_accessors_of_inherited_fields_are_skipped_too():
    schema = build(klass('Base', attributes=[attr('title')]), klass('Child', op('getTitle'), op('kept')),
                   generalizations=[Generalization('g', 'Base', 'Child')])
    assert names(schema, 'Child') == ['kept'] and not schema.warnings


# ------------------------------------------------------------ Python hints
def hint_of(type_name, kind=None, type_id=None, upper=1, schema=None):
    from uml2fmw.mapping.operations import resolve_type
    from uml2fmw.mapping.python import python_type
    schema = schema or build(klass('Member'))
    return python_type(resolve_type(schema, param('p', type_name, kind, type_id, upper=upper)))


@pytest.mark.parametrize('type_name, hint, modules', [
    ('String', 'str', set()), ('Integer', 'int', set()), ('Real', 'float', set()), ('Boolean', 'bool', set()),
    ('Decimal', 'decimal.Decimal', {'decimal'}), ('Date', 'datetime.date', {'datetime'}),
    ('DateTime', 'datetime.datetime', {'datetime'}), ('Duration', 'datetime.timedelta', {'datetime'}),
    ('UUID', 'uuid.UUID', {'uuid'}), ('Json', 'typing.Any', {'typing'}), ('Bytes', 'bytes', set()),
    (None, 'typing.Any', {'typing'}), ('Gadget', 'typing.Any', {'typing'}), ('Member', "'Member'", set()),
])
def test_python_type_hints(type_name, hint, modules):
    assert hint_of(type_name) == (hint, modules)


def test_python_type_hints_of_lists_and_enumerations():
    status = Enumeration('status', 'LoanStatus', [EnumerationLiteral('l1', 'OPEN')])
    schema = build(klass('Member'), enumerations=[status])
    assert hint_of('String', upper=MANY) == ('list[str]', set())
    assert hint_of('Date', upper=MANY) == ('list[datetime.date]', {'datetime'})
    assert hint_of('LoanStatus', 'enumeration', 'status', schema=schema) == ("'LoanStatus'", set())
    assert hint_of('Member', 'class', 'Member', upper=MANY, schema=schema) == ("list['Member']", set())


def test_python_type_hint_of_an_enumeration_can_be_renamed():
    from uml2fmw.mapping.operations import resolve_type
    from uml2fmw.mapping.python import python_type
    status = Enumeration('status', 'LoanStatus', [EnumerationLiteral('l1', 'OPEN')])
    schema = build(klass('Member'), enumerations=[status])
    reference = resolve_type(schema, param('p', 'LoanStatus', 'enumeration', 'status'))
    assert python_type(reference, lambda choices: 'enums.' + choices.name) == ("'enums.LoanStatus'", set())


def test_a_method_cannot_take_the_name_of_a_field_of_a_child_class():
    schema = build(klass('Base', op('title'), op('kept')), klass('Child', attributes=[attr('title')]),
                   generalizations=[Generalization('g', 'Base', 'Child')])
    assert names(schema, 'Base') == ['kept'] and len(schema.warnings) == 1
