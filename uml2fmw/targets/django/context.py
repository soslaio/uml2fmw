# -*- coding: utf-8 -*-
"""Django rendering of the relational schema (:mod:`uml2fmw.mapping.schema`).

The objects built here are consumed by the templates of the ``django``
scaffold; the templates only deal with layout.
"""

import secrets

from ...mapping.python import docstring, method_source, py_literal
from ...mapping.schema import Choices, Default, Entity, Field, Schema, format_literal
from ...utils import pascal_case
from .migration import InitialMigration

#: Order of the keyword arguments in the generated code.
OPTION_ORDER = ('to', 'on_delete', 'max_length', 'max_digits', 'decimal_places', 'choices', 'primary_key',
                'serialize', 'unique', 'null', 'blank', 'default', 'editable', 'auto_now', 'auto_now_add', 'db_index',
                'db_column', 'db_table', 'upload_to', 'related_name', 'related_query_name', 'symmetrical',
                'db_constraint', 'verbose_name', 'help_text', 'db_comment')
SEARCHABLE_FIELDS = frozenset(['CharField', 'EmailField', 'SlugField', 'TextField'])
NOT_LISTED_FIELDS = frozenset(['JSONField', 'BinaryField', 'TextField'])
# Line length limit before a field definition is split over several lines.
MAX_LINE = 99


def default_source(default):
    """(Python source, module to import) of a default value in Django code."""
    if default.kind == Default.VALUE:
        return py_literal(default.value), None
    if default.kind == Default.DECIMAL:
        return 'decimal.Decimal(%s)' % py_literal(default.value), 'decimal'
    if default.kind == Default.ENUM:
        return '%s.%s' % (default.choices.name, default.constant), None
    if default.kind == Default.NOW:
        return 'timezone.now', 'timezone'
    if default.kind == Default.TODAY:
        return 'datetime.date.today', 'datetime'
    if default.kind == Default.UUID4:
        return 'uuid.uuid4', 'uuid'
    return 'list', None


class DjangoField(Field):
    """A field of a generated Django model."""

    @property
    def options(self):
        """Option name -> Python source."""
        options = {}
        if self.is_relation:
            options['to'] = py_literal('self' if self.is_self_reference else self.target.name)
        for key, value in self.values.items():
            if key == 'default':
                options[key] = default_source(value)[0]
            elif key == 'choices':
                options[key] = '%s.choices' % value.name
            elif key == 'on_delete':
                options[key] = 'models.%s' % value
            else:
                options[key] = py_literal(value)
        return options

    def _arguments(self):
        options = self.options
        keys = sorted(options, key=lambda k: OPTION_ORDER.index(k) if k in OPTION_ORDER else len(OPTION_ORDER))
        return [options[k] if k == 'to' else '%s=%s' % (k, options[k]) for k in keys]

    @property
    def definition(self):
        """Single-line definition: 'models.CharField(max_length=255)'."""
        return 'models.%s(%s)' % (self.field_class, ', '.join(self._arguments()))

    @property
    def declaration(self):
        return '%s = %s' % (self.name, self.definition)

    @property
    def source(self):
        """Declaration as written inside the class body (continuation lines are indented)."""
        comment = '  # %s' % self.comment if self.comment else ''
        line = self.declaration + comment
        if len(line) + 4 <= MAX_LINE:
            return line
        arguments = ''.join('\n        %s,' % a for a in self._arguments())
        return '%s = models.%s(%s%s\n    )' % (self.name, self.field_class, comment, arguments)


class DjangoChoices(Choices):
    """``models.TextChoices`` generated from a UML enumeration."""

    @property
    def lines(self):
        return ['%s = %s, %s' % (c, py_literal(v), py_literal(l)) for c, v, l in self.members]

    @property
    def docstring(self):
        return docstring(self.documentation)


class DjangoModel(Entity):
    """A model generated from a UML class."""

    @property
    def bases(self):
        return ', '.join(p.name for p in self.parents) if self.parents else 'models.Model'

    @property
    def docstring(self):
        return docstring(self.classe.documentation)

    @property
    def method_sources(self):
        """Source of the not-implemented methods of the operations of the class (see mapping/operations.py)."""
        return [method_source(self.name, method)[0] for method in self.methods]

    @property
    def method_modules(self):
        """Standard modules the type hints of those methods need."""
        return set().union(*[method_source(self.name, method)[1] for method in self.methods])

    @property
    def url_path(self):
        return self.snake_name.replace('_', '-')

    @property
    def pk_converter(self):
        """Path converter of the primary key in the URLs ('int', 'uuid' or 'str')."""
        key = self.primary_key
        if key is None or key.is_auto or key.field_class in ('IntegerField', 'BigIntegerField',
                                                             'SmallIntegerField', 'PositiveIntegerField',
                                                             'PositiveSmallIntegerField', 'PositiveBigIntegerField'):
            return 'int'
        return 'uuid' if key.field_class == 'UUIDField' else 'str'

    @property
    def missing_pk_value(self):
        """A well-formed primary key that doesn't exist (for the tests)."""
        return {'int': 999999, 'uuid': '00000000-0000-0000-0000-000000000000'}.get(self.pk_converter, 'missing')

    @property
    def missing_pk(self):
        """Python source of a well-formed primary key that doesn't exist (for the tests)."""
        missing = {'int': '999999', 'uuid': "'00000000-0000-0000-0000-000000000000'"}
        return missing.get(self.pk_converter, "'missing'")

    @property
    def meta_options(self):
        """Option -> value of the ``Meta`` class, written explicitly so that Django copies nothing from a parent.

        A concrete model is ordered by its own ``ordering`` or the nearest ancestor's (the rule of every target) and
        takes only its own names; abstract models keep their own options.
        """
        options = dict(self.meta_values)
        if not self.is_abstract and self.ordering_names:
            options['ordering'] = self.ordering_names
        order = ('abstract', 'db_table', 'ordering', 'verbose_name', 'verbose_name_plural')
        return dict((key, options[key]) for key in order if key in options)

    @property
    def meta(self):
        """(option, Python source) of the Meta class."""
        return [(key, py_literal(value)) for key, value in self.meta_options.items()]

    @property
    def has_meta(self):
        """Whether the model has a ``class Meta``: always for a class inheriting from an abstract one, because
        Django gives a model without it the whole ``Meta`` of its abstract parent, names included."""
        return bool(self.meta_options) or any(a.is_abstract for a in self.ancestors)

    @property
    def str_body(self):
        """Expression returned by __str__ (None: inherited)."""
        if self.str_field:
            return 'str(self.%s)' % self.str_field
        if self.str_is_fallback:
            return "'%s #%s' % (type(self).__name__, self.pk)"
        return None

    # Helpers for the admin and forms templates.
    def _admin_fields(self):
        return [f for f in self.all_fields if not f.is_many_to_many and f.field_class not in NOT_LISTED_FIELDS]

    @property
    def list_display(self):
        fields = self._admin_fields()[:5]
        return repr(tuple(f.name for f in fields)) if fields else None

    @property
    def search_fields(self):
        names = [f.name for f in self.all_fields if f.field_class in SEARCHABLE_FIELDS and not f.has_choices]
        return repr(tuple(names[:3])) if names else None

    @property
    def list_filter(self):
        names = [f.name for f in self.all_fields
                 if f.field_class in ('BooleanField', 'DateField', 'DateTimeField') or f.has_choices]
        return repr(tuple(names[:4])) if names else None

    @property
    def form_widgets(self):
        """'name': widget source, for date/time fields (HTML5 inputs)."""
        widgets = []
        for f in self.all_fields:
            if not f.is_editable:
                continue
            if f.field_class == 'DateField':
                widgets.append((f.name, "forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d')"))
            elif f.field_class == 'DateTimeField':
                widgets.append((f.name, "forms.DateTimeInput(attrs={'type': 'datetime-local'}, "
                                        "format='%Y-%m-%dT%H:%M')"))
            elif f.field_class == 'TimeField':
                widgets.append((f.name, "forms.TimeInput(attrs={'type': 'time'}, format='%H:%M')"))
        return widgets


class DjangoApp(Schema):
    """Everything the Django scaffold needs to know about the project."""

    entity_class = DjangoModel
    field_class = DjangoField
    choices_class = DjangoChoices

    def __init__(self, project):
        super(DjangoApp, self).__init__(project)
        self.config_class = pascal_case(self.label) + 'Config'

    @property
    def imports(self):
        """Extra modules needed by models.py."""
        modules = set()
        for model in self.models:
            for field in model.fields:
                if field.default is not None:
                    module = default_source(field.default)[1]
                    if module:
                        modules.add(module)
            modules |= model.method_modules
        return modules

    @property
    def initial_migration(self):
        """The initial migration of the application (see :mod:`.migration`), None without concrete models."""
        return InitialMigration(self) if self.concrete_models else None

    @property
    def requirements(self):
        """Extra packages needed by the project."""
        return ['Pillow'] if self.uses_images else []

    @property
    def uses_images(self):
        return any(f.field_class == 'ImageField' for m in self.models for f in m.fields)

    @property
    def roles_source(self):
        return format_literal([(role.name, role.label, role.description) for role in self.access.roles])

    @property
    def permissions_source(self):
        """Permissions of each concrete model, keyed by Django's model name (lower case class name)."""
        permissions = {}
        for model in self.concrete_models:
            permissions[model.name.lower()] = dict((action, tuple(roles)) for action, roles in
                                                   model.permissions.items())
        return format_literal(permissions)

    @property
    def test_pages_source(self):
        """URL prefix -> (model name, missing primary key) of the models with pages."""
        return format_literal(dict((model.url_path, (model.name.lower(), model.missing_pk_value))
                                   for model in self.view_models))

    @property
    def secret_key(self):
        return 'django-insecure-' + secrets.token_urlsafe(38)


def template_context(project):
    """Variables available to the templates of the django scaffold."""
    app = DjangoApp(project)
    return {'app': app, 'file_expansions': {'+initial+': [('0001_initial', {})] if app.concrete_models else []}}
