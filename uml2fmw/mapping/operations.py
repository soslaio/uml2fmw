# -*- coding: utf-8 -*-
"""Operations of the UML classes as methods of the generated models: which ones are kept, their names and types.

The decisions are taken once, on the relational schema, so Django, FastAPI and Spring Boot generate the same
methods; the targets only write them in their language (the body always raises a "not implemented" error).
An operation is skipped (with a warning, except for the accessors the generator already writes) when its method
would replace one that the framework or the generator defines.
"""

import keyword
import logging
import re

from ..utils import snake_case, strip_accents
from .schema import RESERVED_FIELD_NAMES, TYPE_MAP, normalize_type

logger = logging.getLogger(__name__)

#: Names of Python methods a skipped operation would replace. Django models: the ``Model`` API (and
#: ``get_absolute_url``, which the admin site calls when it exists); SQLAlchemy models: the declarative base.
RESERVED_METHOD_NAMES = RESERVED_FIELD_NAMES | frozenset(['get_absolute_url', 'natural_key'])
#: Names of Java methods a skipped operation would replace: ``java.lang.Object`` and what the entities define
#: (``primaryKey`` of the generated ``Identified`` interface).
RESERVED_JAVA_METHODS = frozenset([
    'toString', 'equals', 'hashCode', 'getClass', 'notify', 'notifyAll', 'wait', 'clone', 'finalize', 'primaryKey',
])
#: Methods Django adds to the models by itself: ``get_<field>_display`` and ``get_next_by_<field>``.
DJANGO_DYNAMIC_METHOD = re.compile(r'^get_(?:.+_display|(?:next|previous)_by_.+)$')
#: Parameter names a method of the generated Python class cannot take.
RESERVED_PARAMETER_NAMES = frozenset(['self', 'cls'])
JAVA_KEYWORDS = frozenset('''
abstract assert boolean break byte case catch char class const continue default do double else enum extends false
final finally float for goto if implements import instanceof int interface long native new null package private
protected public return short static strictfp super switch synchronized this throw throws transient true try void
volatile while var record yield sealed permits
'''.split())
ACCESSOR = re.compile(r'^(?:get|set)(.+)$')
VOID_TYPES = frozenset(['void', 'none'])


class TypeRef(object):
    """Type of a parameter or return value, already resolved against the schema.

    ``kind`` is 'field' (a primitive, with its Django ``field_class``), 'model' (``entity``), 'choices' (an
    enumeration, in ``choices``) or 'any' (no type, or a type that is not known: ``unknown`` has its name).
    """

    def __init__(self, kind, field_class=None, entity=None, choices=None, many=False, unknown=None):
        self.kind = kind
        self.field_class = field_class
        self.entity = entity
        self.choices = choices
        self.many = many
        self.unknown = unknown

    def __repr__(self):
        target = self.field_class or self.entity or self.choices or self.unknown
        return '<TypeRef %s%s%s>' % (self.kind, ' %s' % target if target else '', ' many' if self.many else '')

    @property
    def key(self):
        """What makes two types the same one when a method is redefined in a child class."""
        target = self.field_class or (self.entity.name if self.entity else None) or \
            (self.choices.name if self.choices else None)
        return (self.kind, target, self.many)


class Argument(object):
    """Parameter of a method, with its name in Python and in Java."""

    def __init__(self, name, java_name, type):
        self.name = name
        self.java_name = java_name
        self.type = type


class Method(object):
    """An operation of a class that becomes a not-implemented method of its model."""

    def __init__(self, operation, name, java_name, arguments, returns):
        self.operation = operation
        self.name = name            # snake_case, as written in Python
        self.java_name = java_name  # camelCase, as written in Java
        self.arguments = arguments
        self.returns = returns      # TypeRef, or None when the method returns nothing
        self.is_static = operation.is_static
        self.documentation = operation.documentation

    def __repr__(self):
        return '<Method %s>' % self.name

    @property
    def signature(self):
        """Parameter and return types: what a child class must keep to redefine the method."""
        return (tuple(a.type.key for a in self.arguments), self.returns.key if self.returns else None)


# ---------------------------------------------------------------------- names
def python_method_name(name):
    """Name of a method or parameter in Python: 'lateFee' -> 'late_fee'; reserved words get a trailing '_'."""
    result = re.sub(r'_+', '_', snake_case(name)).strip('_')
    if not result:
        return ''
    if result[0].isdigit():
        result = 'm_' + result
    return result + '_' if keyword.iskeyword(result) or result in RESERVED_PARAMETER_NAMES else result


def java_method_name(name):
    """Name of a method or parameter in Java: 'late_fee' and 'LateFee' -> 'lateFee'; keywords get a trailing '_'."""
    parts = [p for p in re.split(r'[^0-9a-zA-Z]+', strip_accents(name or '')) if p]
    if not parts:
        return ''
    result = parts[0][:1].lower() + parts[0][1:] + ''.join(p[:1].upper() + p[1:] for p in parts[1:])
    if result[0].isdigit():
        result = 'm' + result[:1].upper() + result[1:]
    return result + '_' if result in JAVA_KEYWORDS else result


def _unique(name, taken, join):
    result, counter = name, 2
    while result in taken:
        result = '%s%s%d' % (name, join, counter)
        counter += 1
    taken.add(result)
    return result


# ---------------------------------------------------------------------- types
def resolve_type(schema, item):
    """:class:`TypeRef` of a parameter or return value of an operation (``None`` for 'void')."""
    base, _ = normalize_type(item.attr_type)
    if item.attr_type and base in VOID_TYPES:
        return None
    many = bool(item.is_many)
    entity = schema._by_class_id.get(item.type_id) if item.type_kind == 'class' else None
    choices = schema._choices_by_id.get(item.type_id) if item.type_kind == 'enumeration' else None
    if entity is not None:
        return TypeRef('model', entity=entity, many=many)
    if choices is not None:
        return TypeRef('choices', choices=choices, many=many)
    if item.type_kind == 'datatype':
        return TypeRef('field', field_class='JSONField', many=many)
    if not item.attr_type:
        return TypeRef('any', many=many)
    if base in TYPE_MAP:
        return TypeRef('field', field_class=TYPE_MAP[base], many=many)
    choices = next((c for c in schema.choices if c.enumeration.name == item.attr_type), None)
    if choices is not None:
        return TypeRef('choices', choices=choices, many=many)
    entity = next((m for m in schema.models if m.classe.name == item.attr_type), None)
    if entity is not None:
        return TypeRef('model', entity=entity, many=many)
    return TypeRef('any', many=many, unknown=item.attr_type)


# ---------------------------------------------------------------------- rules
def _taken_by_fields(entity):
    """Names a method of the model cannot take: fields (also those of the child classes, which inherit the
    method), their ``<name>_id`` columns and reverse accessors."""
    names = set()
    family = [entity] + [model for model in entity.schema.models if entity in model.ancestors]
    for member in family:
        for field in member.all_fields:
            names.add(field.name)
            if field.is_foreign_key:
                names.add(field.name + '_id')
    for model in entity.schema.models:
        for field in model.fields:
            if field.is_relation and field.target is entity:
                related = field.values.get('related_name')
                lower = model.name.lower()
                names.update([related.replace('%(class)s', lower)] if related else [lower, lower + '_set'])
    return names


def _accessor_attributes(entity):
    """Lower-case names of the attributes whose getters and setters the generated entities already have."""
    names = set(f.name.replace('_', '').lower() for f in entity.all_fields)
    names.add('id')
    return names


def _check(entity, operation, name, java_name, kept, java_kept):
    """Why an operation is not generated ('' when it is, None when it is skipped without a warning)."""
    if not name or not java_name:
        return 'its name cannot be the name of a method'
    if operation.name.startswith('__') or name.startswith('__'):
        return 'special method names are not generated'
    accessor = ACCESSOR.match(java_name)
    if accessor and accessor.group(1).replace('_', '').lower() in _accessor_attributes(entity):
        return None
    if name in RESERVED_METHOD_NAMES or DJANGO_DYNAMIC_METHOD.match(name):
        return '"%s" is a method of the model classes of the framework' % name
    if java_name in RESERVED_JAVA_METHODS:
        return '"%s" is a method every Java object has' % java_name
    if name in _taken_by_fields(entity):
        return 'the class has a field with that name'
    if name in kept or java_name in java_kept:
        return 'the class already has a method with that name (overloads are not generated)'
    return ''


def plan_methods(entity):
    """The operations of ``entity``'s class that become methods, in order, as a list of :class:`Method`."""
    schema = entity.schema
    kept, java_kept, methods = set(), set(), []
    inherited = {}
    for ancestor in reversed(entity.ancestors):
        for method in ancestor.methods:
            inherited[method.name] = method
    for operation in entity.classe.operations:
        name = python_method_name(operation.name)
        java_name = java_method_name(operation.name)
        problem = _check(entity, operation, name, java_name, kept, java_kept)
        where = '%s.%s' % (entity.classe.name, operation.name)
        if problem is None:
            logger.debug('Operation "%s" is not generated: the model already has that accessor.', where)
            continue
        if problem:
            schema.warn('Operation "%s" is not generated: %s.', where, problem)
            continue
        taken_names, taken_java = set(), set()
        arguments = []
        for number, parameter in enumerate(operation.parameters, 1):
            kind = resolve_type(schema, parameter)
            if kind is None:
                kind = TypeRef('any')
            if kind.unknown:
                schema.warn('Parameter "%s" of operation "%s" has the unknown type "%s"; using the most general type.',
                            parameter.name, where, kind.unknown)
            arguments.append(Argument(
                _unique(python_method_name(parameter.name) or 'arg%d' % number, taken_names, '_'),
                _unique(java_method_name(parameter.name) or 'arg%d' % number, taken_java, ''), kind))
        returns = resolve_type(schema, operation.return_type) if operation.return_type is not None else None
        if returns is not None and returns.unknown:
            schema.warn('The return type of operation "%s" is the unknown type "%s"; using the most general type.',
                        where, returns.unknown)
        method = Method(operation, name, java_name, arguments, returns)
        parent = inherited.get(name)
        if parent is not None and (parent.signature != method.signature or parent.is_static != method.is_static):
            schema.warn('Operation "%s" is not generated: it redefines a method of a parent class with other '
                        'parameters or return type.', where)
            continue
        kept.add(name)
        java_kept.add(java_name)
        methods.append(method)
    return methods


__all__ = ['Argument', 'Method', 'TypeRef', 'java_method_name', 'plan_methods', 'python_method_name', 'resolve_type']
