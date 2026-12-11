# -*- coding: utf-8 -*-
"""Initial migration of the generated Django application.

The migration is written from the same schema objects that render ``models.py``, so that both describe the same
state and ``makemigrations --check`` finds nothing to migrate. Every model is created with its plain fields and all
the relationships are added afterwards, which makes self references and cycles between classes work without
computing a dependency graph between them.
"""

import textwrap

from ...mapping.python import py_literal
from ...mapping.schema import Default

PRIMARY_KEY_ID = "models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')"


def default_value_source(default):
    """(Python source, module to import) of a default value as migrations write it."""
    if default.kind == Default.ENUM:  # Migrations hold the value, not the member of a class of the application.
        return py_literal(default.choices.value_of(default.constant)), None
    from .context import default_source
    return default_source(default)


def choices_source(choices):
    """Literal list of ``(value, label)`` of an enumeration."""
    return '[%s]' % ', '.join('(%s, %s)' % (py_literal(value), py_literal(label)) for _, value, label in
                              choices.members)


def field_options(field, model, label):
    """Option name -> Python source of a field of ``model`` as a migration writes it."""
    options = dict(field.options)
    if field.is_relation:
        options['to'] = py_literal('%s.%s' % (label, (model if field.is_self_reference else field.target).name))
    if field.has_choices:
        options['choices'] = choices_source(field.choices)
    default = field.default
    if default is not None:
        options['default'] = default_value_source(default)[0]
    return options


def field_modules(model):
    """Modules used by the defaults of the fields of ``model``."""
    return set(default_value_source(f.default)[1] for f in model.table_fields if f.default is not None) - {None}


def parent_link(parent, first, label):
    """The ``<parent>_ptr`` field of a class in multi-table inheritance, as Django creates it."""
    arguments = ['auto_created=True', 'on_delete=models.CASCADE', 'parent_link=True']
    if first:
        arguments += ['primary_key=True', 'serialize=False']
    arguments.append('to=%s' % py_literal('%s.%s' % (label, parent.name)))
    return ('%s_ptr' % parent.name.lower(), 'models.OneToOneField(%s)' % ', '.join(arguments))


class InitialMigration(object):
    """Source of ``0001_initial.py`` for the concrete models of a :class:`~.context.DjangoApp`."""

    def __init__(self, app):
        self.app = app
        self.label = app.label
        self.models = self._ordered(app.concrete_models)

    # ------------------------------------------------------------------ order
    @staticmethod
    def _ordered(models):
        """The models with their concrete parents first (multi-table inheritance needs the parent table)."""
        ordered = []

        def visit(model):
            if model in ordered:
                return
            for parent in model.parents:
                if not parent.is_abstract:
                    visit(parent)
            ordered.append(model)

        for model in models:
            visit(model)
        return ordered

    # ----------------------------------------------------------------- fields
    def _field(self, field, model):
        arguments = field_options(field, model, self.label)
        if field.is_primary_key:  # Django records that a primary key is not serialized
            arguments['serialize'] = 'False'
        from .context import OPTION_ORDER
        keys = sorted(arguments, key=lambda k: OPTION_ORDER.index(k) if k in OPTION_ORDER else len(OPTION_ORDER))
        return 'models.%s(%s)' % (field.field_class, ', '.join('%s=%s' % (k, arguments[k]) for k in keys))

    def fields_of(self, model):
        """[(name, definition)] of the fields created with the model."""
        concrete_parents = [p for p in model.parents if not p.is_abstract]
        fields = [parent_link(p, number == 0, self.label) for number, p in enumerate(concrete_parents)]
        if not concrete_parents and not any(f.is_primary_key for f in model.table_fields):
            fields.append(('id', PRIMARY_KEY_ID))
        fields += [(f.name, self._field(f, model)) for f in model.table_fields if not f.is_relation]
        return fields

    def deferred_fields_of(self, model):
        """[(name, definition)] of the relationships added after every model exists."""
        return [(f.name, self._field(f, model)) for f in model.table_fields if f.is_relation]

    # ----------------------------------------------------------------- source
    @property
    def modules(self):
        """Modules the migration imports besides ``django.db.models``."""
        modules = set()
        for model in self.models:
            modules |= field_modules(model)
        return modules

    @property
    def operations_source(self):
        """The operations as the body of the ``operations`` list of the migration."""
        return '\n'.join(textwrap.indent(operation, ' ' * 8) for operation in self.operations())

    def operations(self):
        """Source of the operations, one string each (at the indentation of the ``operations`` list)."""
        result = []
        for model in self.models:
            lines = ['migrations.CreateModel(', '    name=%s,' % py_literal(model.name), '    fields=[']
            lines += ['        (%s, %s),' % (py_literal(name), definition) for name, definition in
                      self.fields_of(model)]
            lines.append('    ],')
            options = dict((k, v) for k, v in model.meta_options.items() if k != 'abstract')
            if options:
                lines.append('    options={')
                lines += ['        %s: %s,' % (py_literal(name), py_literal(value)) for name, value in
                          options.items()]
                lines.append('    },')
            bases = [py_literal('%s.%s' % (self.label, p.name)) for p in model.parents if not p.is_abstract]
            if bases:
                lines.append('    bases=(%s%s),' % (', '.join(bases), ',' if len(bases) == 1 else ''))
            lines.append('),')
            result.append('\n'.join(lines))
        for model in self.models:
            for name, definition in self.deferred_fields_of(model):
                result.append('\n'.join([
                    'migrations.AddField(', '    model_name=%s,' % py_literal(model.name.lower()),
                    '    name=%s,' % py_literal(name), '    field=%s,' % definition, '),']))
        return result
