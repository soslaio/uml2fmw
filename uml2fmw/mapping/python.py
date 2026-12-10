# -*- coding: utf-8 -*-
"""Python source helpers shared by the targets that generate Python code (Django and FastAPI)."""


def py_literal(value):
    """Python source of a literal value."""
    return repr(value)


def docstring(text, indent='    '):
    """Docstring source for ``text`` (safe for any content)."""
    text = (text or '').strip().replace('\\', '\\\\').replace('"""', '\\"\\"\\"')
    if not text:
        return ''
    lines = text.splitlines()
    if len(lines) == 1:
        return '"""%s"""' % lines[0]
    body = '\n'.join((indent + line) if line.strip() else '' for line in lines[1:])
    return '"""%s\n%s\n%s"""' % (lines[0], body, indent)


#: Field type -> Python type hint, as written in the generated source (modules are named in full).
PYTHON_TYPES = {
    'CharField': 'str', 'TextField': 'str', 'SlugField': 'str', 'EmailField': 'str', 'URLField': 'str',
    'GenericIPAddressField': 'str', 'FileField': 'str', 'ImageField': 'str', 'FilePathField': 'str',
    'IntegerField': 'int', 'AutoField': 'int', 'PositiveIntegerField': 'int', 'SmallIntegerField': 'int',
    'SmallAutoField': 'int', 'PositiveSmallIntegerField': 'int', 'BigIntegerField': 'int', 'BigAutoField': 'int',
    'PositiveBigIntegerField': 'int',
    'BooleanField': 'bool', 'FloatField': 'float', 'DecimalField': 'decimal.Decimal',
    'DateField': 'datetime.date', 'DateTimeField': 'datetime.datetime', 'TimeField': 'datetime.time',
    'DurationField': 'datetime.timedelta', 'UUIDField': 'uuid.UUID', 'JSONField': 'typing.Any',
    'BinaryField': 'bytes',
}


def python_type(type_ref, choices_name=None):
    """Type hint of a parameter or return value, and the standard modules it needs: ``(hint, modules)``.

    ``type_ref`` is a :class:`~uml2fmw.mapping.operations.TypeRef`. Classes and enumerations are written as strings
    (they may be defined later in the module); ``choices_name`` gives the name of an enumeration in the module
    (default: its name).
    """
    if type_ref.kind == 'field':
        hint = PYTHON_TYPES.get(type_ref.field_class, 'typing.Any')
    elif type_ref.kind == 'model':
        hint = repr(type_ref.entity.name)
    elif type_ref.kind == 'choices':
        hint = repr(choices_name(type_ref.choices) if choices_name else type_ref.choices.name)
    else:
        hint = 'typing.Any'
    if type_ref.many:
        hint = 'list[%s]' % hint
    modules = set(module for module in ('datetime', 'decimal', 'typing', 'uuid') if module + '.' in hint)
    return hint, modules


def method_source(class_name, method, choices_name=None, indent='    '):
    """Source of the not-implemented method of a model class, and the standard modules its type hints need.

    ``method`` is a :class:`~uml2fmw.mapping.operations.Method`. The source is indented for a method of a class and
    starts with a blank line, so the methods are separated from what comes before.
    """
    modules = set()
    arguments = [] if method.is_static else ['self']
    for argument in method.arguments:
        hint, needed = python_type(argument.type, choices_name)
        modules |= needed
        arguments.append('%s: %s' % (argument.name, hint))
    returns = 'None'
    if method.returns is not None:
        returns, needed = python_type(method.returns, choices_name)
        modules |= needed
    lines = ['']
    if method.is_static:
        lines.append(indent + '@staticmethod')
    lines.append('%sdef %s(%s) -> %s:' % (indent, method.name, ', '.join(arguments), returns))
    doc = docstring(method.documentation, indent * 2)
    if doc:
        lines.append(indent * 2 + doc)
    lines.append('%sraise NotImplementedError(%s)' % (
        indent * 2, py_literal('%s.%s is not implemented yet' % (class_name, method.name))))
    return '\n'.join(lines) + '\n', modules
