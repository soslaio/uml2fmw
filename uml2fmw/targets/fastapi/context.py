# -*- coding: utf-8 -*-
"""FastAPI rendering of the relational schema: SQLAlchemy 2.0 models, Pydantic v2 schemas and CRUD routers.

Mapping of the schema (see ``docs/mapping.md``):

* concrete entities -> declarative classes; abstract entities are not generated,
  their fields are copied into their concrete descendants;
* inheritance between concrete entities -> joined table inheritance (the child
  table's primary key references the parent's), with an ``entity_type``
  discriminator in the root table;
* foreign keys -> ``<name>_id`` column + ``relationship()``; many-to-many ->
  association table; ``on_delete`` -> ``ondelete`` of the foreign key (enforced
  by the database: the generated app turns foreign keys on for SQLite);
* enumerations -> ``enum.Enum`` subclasses (stored as their values).

The API uses three schemas per entity: ``<Entity>Create`` (POST), ``<Entity>Update``
(PATCH, every field optional) and ``<Entity>Read`` (responses, with related
objects as ``{pk, label}`` references).
"""

import keyword

from ...mapping.api import DEFAULT_LENGTHS, ON_DELETE_SQL, POSITIVE_FIELDS, ApiEntity, ApiField, ApiSchema
from ...mapping.python import docstring, method_source, py_literal
from ...mapping.schema import Choices, Default, format_literal, pluralize
from ...utils import pascal_case
from .migration import InitialMigration

#: Field type -> (SQLAlchemy type, Python type, TypeScript type, form input).
TYPES = {
    'CharField': ('sa.String({length})', 'str', 'string', 'string'),
    'TextField': ('sa.Text', 'str', 'string', 'text'),
    'SlugField': ('sa.String({length})', 'str', 'string', 'string'),
    'EmailField': ('sa.String({length})', 'str', 'string', 'email'),
    'URLField': ('sa.String({length})', 'str', 'string', 'url'),
    'GenericIPAddressField': ('sa.String(39)', 'str', 'string', 'string'),
    'FileField': ('sa.String({length})', 'str', 'string', 'string'),
    'ImageField': ('sa.String({length})', 'str', 'string', 'string'),
    'FilePathField': ('sa.String({length})', 'str', 'string', 'string'),
    'IntegerField': ('sa.Integer', 'int', 'number', 'integer'),
    'AutoField': ('sa.Integer', 'int', 'number', 'integer'),
    'SmallIntegerField': ('sa.SmallInteger', 'int', 'number', 'integer'),
    'SmallAutoField': ('sa.SmallInteger', 'int', 'number', 'integer'),
    'BigIntegerField': ('sa.BigInteger', 'int', 'number', 'integer'),
    'BigAutoField': ("sa.BigInteger().with_variant(sa.Integer, 'sqlite')", 'int', 'number', 'integer'),
    'PositiveIntegerField': ('sa.Integer', 'int', 'number', 'integer'),
    'PositiveSmallIntegerField': ('sa.SmallInteger', 'int', 'number', 'integer'),
    'PositiveBigIntegerField': ('sa.BigInteger', 'int', 'number', 'integer'),
    'BooleanField': ('sa.Boolean', 'bool', 'boolean', 'boolean'),
    'FloatField': ('sa.Float', 'float', 'number', 'number'),
    'DecimalField': ('sa.Numeric({max_digits}, {decimal_places})', 'decimal.Decimal', 'string', 'decimal'),
    'DateField': ('sa.Date', 'datetime.date', 'string', 'date'),
    'DateTimeField': ('sa.DateTime(timezone=True)', 'datetime.datetime', 'string', 'datetime'),
    'TimeField': ('sa.Time', 'datetime.time', 'string', 'time'),
    'DurationField': ('sa.Interval', 'datetime.timedelta', 'string', 'duration'),
    'UUIDField': ('sa.Uuid', 'uuid.UUID', 'string', 'uuid'),
    'JSONField': ('sa.JSON', 'typing.Any', 'unknown', 'json'),
    'BinaryField': ('sa.LargeBinary', 'bytes', 'string', 'binary'),
}
MAX_LINE = 115


def default_python(default):
    """Python source of a default value in the FastAPI code (SQLAlchemy and Pydantic)."""
    if default.kind == Default.VALUE:
        return py_literal(default.value)
    if default.kind == Default.DECIMAL:
        return 'decimal.Decimal(%s)' % py_literal(default.value)
    if default.kind == Default.ENUM:
        return 'enums.%s.%s' % (default.choices.name, default.constant)
    if default.kind == Default.NOW:
        return 'utcnow'
    if default.kind == Default.TODAY:
        return 'datetime.date.today'
    if default.kind == Default.UUID4:
        return 'uuid.uuid4'
    return 'list'


def call(function, arguments, indent='    ', prefix=''):
    """``function(arg, ...)`` on one line, or one argument per line when too long.

    ``prefix`` is the text before the call on the same line (e.g. ``name: Mapped[int] = ``).
    """
    line = '%s(%s)' % (function, ', '.join(arguments))
    if len(indent) + len(prefix) + len(line) <= MAX_LINE or not arguments:
        return line
    inner = indent + '    '
    return '%s(\n%s\n%s)' % (function, ''.join('%s%s,\n' % (inner, a) for a in arguments).rstrip('\n'), indent)


class PythonChoices(Choices):
    """``enum.Enum`` generated from a UML enumeration."""

    @property
    def lines(self):
        return ['%s = %s' % (constant, py_literal(value)) for constant, value, _ in self.members]

    @property
    def docstring(self):
        return docstring(self.documentation)


class FastApiField(ApiField):
    """A field rendered as SQLAlchemy column/relationship and Pydantic attributes."""

    # ------------------------------------------------------------ basic info
    @property
    def python_type(self):
        if self.is_relation:
            return self.target.pk_python_type
        if self.has_choices:
            return 'enums.%s' % self.choices.name
        return TYPES[self.field_class][1]

    @property
    def sa_type(self):
        if self.has_choices:
            return ('sa.Enum(enums.%s, native_enum=False, length=%d, values_callable=enum_values)'
                    % (self.choices.name, self.choices.max_length))
        template = TYPES[self.field_class][0]
        return template.format(length=self.values.get('max_length', DEFAULT_LENGTHS.get(self.field_class, 255)),
                               max_digits=self.values.get('max_digits', 10),
                               decimal_places=self.values.get('decimal_places', 2))

    @property
    def api_default(self):
        """Python source of the default in the Create schema (None when required)."""
        if self.is_required_on_create:
            return None
        if self.is_many_to_many:
            return '[]'
        default = self.default
        if default is not None and not default.is_callable:
            return default_python(default)
        if default is not None and default.kind == Default.LIST:
            return '[]'
        if self.is_nullable or default is not None:
            return 'None'
        return "''"

    def _constraints(self):
        constraints = []
        if self.is_many_to_many:
            if not self.is_blank:
                constraints.append('min_length=1')
            return constraints
        if self.is_relation or self.has_choices:
            return constraints
        if TYPES[self.field_class][1] == 'str' and self.field_class != 'TextField':
            length = self.values.get('max_length', DEFAULT_LENGTHS.get(self.field_class, 39))
            constraints.append('max_length=%d' % length)
        if self.field_class == 'DecimalField':
            constraints.append('max_digits=%d' % self.values.get('max_digits', 10))
            constraints.append('decimal_places=%d' % self.values.get('decimal_places', 2))
        if self.field_class in POSITIVE_FIELDS:
            constraints.append('ge=0')
        return constraints

    def _documentation(self):
        arguments = ['title=%s' % py_literal(self.verbose_name[:1].upper() + self.verbose_name[1:])]
        if self.help_text:
            arguments.append('description=%s' % py_literal(self.help_text))
        return arguments

    # -------------------------------------------------------------- Pydantic
    def _write_type(self):
        if self.is_many_to_many:
            return 'list[%s]' % self.target.pk_python_type
        if self.field_class == 'JSONField' and self.default is not None and self.default.kind == Default.LIST:
            return 'list[typing.Any]'
        return self.python_type

    @property
    def create_declaration(self):
        python_type = self._write_type()
        default = self.api_default
        if default == 'None':
            python_type = 'typing.Optional[%s]' % python_type
        arguments = []
        if default == '[]':
            arguments.append('default_factory=list')
        elif default is not None:
            arguments.append('default=%s' % default)
        arguments += self._constraints() + self._documentation()
        prefix = '%s: %s = ' % (self.write_name, python_type)
        return prefix + call('Field', arguments, prefix=prefix)

    @property
    def update_declaration(self):
        arguments = ['default=None'] + self._constraints() + self._documentation()
        prefix = '%s: typing.Optional[%s] = ' % (self.write_name, self._write_type())
        return prefix + call('Field', arguments, prefix=prefix)

    @property
    def read_declarations(self):
        if self.is_many_to_many:
            return ['%s: list[ObjectRef] = []' % self.name]
        if self.is_foreign_key:
            return ['%s: typing.Optional[%s] = None' % (self.column_name, self.python_type),
                    '%s: typing.Optional[ObjectRef] = None' % self.name]
        python_type = self._write_type()
        if self.is_nullable:
            return ['%s: typing.Optional[%s] = None' % (self.name, python_type)]
        return ['%s: %s' % (self.name, python_type)]

    # ------------------------------------------------------------ SQLAlchemy
    def _annotation(self, python_type):
        return 'Mapped[typing.Optional[%s]]' % python_type if self.is_nullable else 'Mapped[%s]' % python_type

    def _column_arguments(self, entity):
        arguments = []
        if self.values.get('db_column'):
            arguments.append(py_literal(self.values['db_column']))
        arguments.append(self.sa_type)
        if self.is_primary_key or self.is_auto:
            arguments.append('primary_key=True')
        if self.values.get('unique'):
            arguments.append('unique=True')
        if self.values.get('db_index'):
            arguments.append('index=True')
        default = self.default
        if self.values.get('auto_now') or self.values.get('auto_now_add'):
            function = 'datetime.date.today' if self.field_class == 'DateField' else 'utcnow'
            arguments.append('default=%s' % function)
            if self.values.get('auto_now'):
                arguments.append('onupdate=%s' % function)
        elif default is not None:
            arguments.append('default=%s' % default_python(default))
        elif self.is_blank and not self.is_nullable and TYPES[self.field_class][1] == 'str':
            arguments.append("default=''")
        if self.values.get('db_comment'):
            arguments.append('comment=%s' % py_literal(self.values['db_comment']))
        return arguments

    def column_source(self, entity):
        """``name: Mapped[...] = mapped_column(...)`` for a plain field (inside ``entity``'s class)."""
        prefix = '%s: %s = ' % (self.name, self._annotation(self.python_type))
        return prefix + call('mapped_column', self._column_arguments(entity), prefix=prefix)

    def relationship_sources(self, entity, association_table=None):
        """Declarations of a relationship in ``entity``'s class (column + relationship for foreign keys)."""
        target = self.target
        target_name = entity.name if self.is_self_reference else target.name
        lines = []
        if self.is_foreign_key:
            ondelete = ON_DELETE_SQL.get(self.values.get('on_delete', 'PROTECT'))
            foreign_key = ['%s' % py_literal('%s.%s' % (target.table_name, target.pk_name))]
            if ondelete:
                foreign_key.append('ondelete=%s' % py_literal(ondelete))
            arguments = ['sa.ForeignKey(%s)' % ', '.join(foreign_key)]
            if self.field_class == 'OneToOneField':
                arguments.append('unique=True')
            if self.values.get('db_index'):
                arguments.append('index=True')
            prefix = '%s: %s = ' % (self.column_name, self._annotation(target.pk_python_type))
            lines.append(prefix + call('mapped_column', arguments, prefix=prefix))
            relationship = [py_literal(target_name), 'foreign_keys=%s' % py_literal('%s.%s' % (
                entity.name, self.column_name))]
            if target.root is entity.root:  # reference inside the same table hierarchy
                relationship.append('remote_side=%s' % py_literal('%s.%s' % (target_name, target.pk_name)))
            prefix = '%s: Mapped[typing.Optional[%s]] = ' % (self.name, py_literal(target_name))
            lines.append(prefix + call('relationship', relationship, prefix=prefix))
        else:
            table, owner_column, target_column = association_table
            relationship = [py_literal(target_name), 'secondary=%s' % table,
                            'primaryjoin=%s' % py_literal('%s.%s == %s.c.%s' % (entity.name, entity.pk_name, table,
                                                                                owner_column)),
                            'secondaryjoin=%s' % py_literal('%s.%s == %s.c.%s' % (target_name, target.pk_name,
                                                                                  table, target_column))]
            prefix = '%s: Mapped[list[%s]] = ' % (self.name, py_literal(target_name))
            lines.append(prefix + call('relationship', relationship, prefix=prefix))
        return lines


class FastApiEntity(ApiEntity):
    """An entity rendered as SQLAlchemy model, Pydantic schemas and router."""

    # ---------------------------------------------------------------- names
    @property
    def module_name(self):
        return self.snake_name + ('_' if keyword.iskeyword(self.snake_name) else '')

    @property
    def function_suffix(self):
        return self.snake_name

    @property
    def plural_function_suffix(self):
        return pluralize(self.snake_name)

    @property
    def docstring(self):
        return docstring(self.classe.documentation)

    @property
    def method_sources(self):
        """Source of the not-implemented methods of the operations of the class and of its abstract ancestors.

        Abstract classes have no model of their own (their columns are copied into the concrete classes, see
        ``table_fields``), so their methods are copied too, except those the class redefines. A concrete parent
        already has the methods of its own abstract ancestors, which this class inherits from it.
        """
        seen = set(method.name for method in self.methods)
        methods, pending = [], list(self.parents)
        while pending:
            parent = pending.pop(0)
            if parent.is_abstract:
                methods = [m for m in parent.methods if m.name not in seen] + methods
                seen.update(m.name for m in parent.methods)
                pending.extend(parent.parents)
        return [method_source(self.name, method, lambda choices: 'enums.' + choices.name)[0]
                for method in methods + list(self.methods)]

    # ---------------------------------------------------------- hierarchy/pk
    @property
    def pk_python_type(self):
        return self.pk_field.python_type if self.pk_field is not None else 'int'

    @property
    def pk_sa_type(self):
        return self.pk_field.sa_type if self.pk_field is not None else 'sa.Integer'

    # ------------------------------------------------------------ SQLAlchemy
    @property
    def bases(self):
        parent = self.concrete_parent
        if len([p for p in self.parents if not p.is_abstract]) > 1:
            self.schema.warn('"%s" has several concrete parents; only "%s" is used by SQLAlchemy.', self.name,
                             parent.name)
        return parent.name if parent is not None else 'database.Base'

    @property
    def association_tables(self):
        """Sources of the association tables of the many-to-many fields of this entity."""
        sources = []
        for field in self.table_fields:
            if not field.is_many_to_many:
                continue
            table, owner_column, target_column = self.association_table(field)
            target = self if field.is_self_reference else field.target
            columns = [
                "sa.Column(%s, sa.ForeignKey(%s, ondelete='CASCADE'), primary_key=True)" % (
                    py_literal(owner_column), py_literal('%s.%s' % (self.table_name, self.pk_name))),
                "sa.Column(%s, sa.ForeignKey(%s, ondelete='CASCADE'), primary_key=True)" % (
                    py_literal(target_column), py_literal('%s.%s' % (target.table_name, target.pk_name))),
            ]
            sources.append('%s = %s' % (table, call('sa.Table', [py_literal(table), 'database.Base.metadata']
                                                    + columns, indent='')))
        return sources

    @property
    def body_lines(self):
        """Declarations of the class body of the SQLAlchemy model."""
        lines = ['__tablename__ = %s' % py_literal(self.table_name)]
        parent = self.concrete_parent
        if parent is not None:
            arguments = ["sa.ForeignKey(%s, ondelete='CASCADE')" % py_literal('%s.%s' % (parent.table_name,
                                                                                         parent.pk_name)),
                         'primary_key=True']
            prefix = '%s: Mapped[%s] = ' % (self.pk_name, self.pk_python_type)
            lines.append(prefix + call('mapped_column', [self.pk_sa_type] + arguments, prefix=prefix))
        elif self.pk_field is None:
            lines.append('id: Mapped[int] = mapped_column(sa.Integer, primary_key=True)')
        if self.is_polymorphic:
            arguments = ['%r: %r' % ('polymorphic_identity', self.snake_name)]
            if parent is None:
                lines.append('%s: Mapped[str] = mapped_column(sa.String(50))' % self.discriminator)
                arguments.append('%r: %r' % ('polymorphic_on', self.discriminator))
            else:
                arguments.append("'inherit_condition': %s == %s.%s" % (self.pk_name, parent.name, parent.pk_name))
            lines.append('__mapper_args__ = {%s}' % ', '.join(arguments))
        for field in self.table_fields:
            if field.is_relation:
                association = self.association_table(field) if field.is_many_to_many else None
                lines.extend(field.relationship_sources(self, association))
            else:
                lines.append(field.column_source(self))
        return lines

    @property
    def str_body(self):
        field = self.representation_field
        if field:
            return 'str(self.%s)' % field
        return "'%%s #%%s' %% (type(self).__name__, self.%s)" % self.pk_name

    @property
    def ordering(self):
        """Sources of the ORDER BY expressions of the list endpoint."""
        names = self.ordering_names
        available = dict((f.name, f) for f in self.all_fields)
        result = []
        for name in names:
            descending = name.startswith('-')
            name = name.lstrip('-')
            field = available.get(name)
            column = field.column_name if field is not None else self.pk_name
            if field is not None and field.is_many_to_many:
                continue
            result.append('models.%s.%s%s' % (self.name, column, '.desc()' if descending else ''))
        return result or ['models.%s.%s' % (self.name, self.pk_name)]

    # -------------------------------------------------------------- Pydantic
    @property
    def read_lines(self):
        lines = []
        if self.pk_field is None:
            lines.append('id: int')
        for field in self.api_fields:
            lines.extend(field.read_declarations)
        return lines


class FastApiApp(ApiSchema):
    """Everything the FastAPI scaffold needs to know about the project."""

    entity_class = FastApiEntity
    field_class = FastApiField
    choices_class = PythonChoices

    @property
    def module_imports(self):
        """Standard modules needed by models.py/schemas.py."""
        return ['datetime', 'decimal', 'enum', 'typing', 'uuid']

    @property
    def file_expansions(self):
        return {'+model+': [(m.module_name, {'model': m}) for m in self.api_models]}

    @property
    def config_class(self):
        return pascal_case(self.label)

    @property
    def test_specs(self):
        """Python source of the description of the endpoints used by the generated tests."""
        return format_literal(self.test_spec_data)

    def _used(self, sources, modules):
        text = '\n'.join(sources)
        return [m for m in modules if m + '.' in text]

    @property
    def models_imports(self):
        """Standard modules used by models.py ('datetime' is always used by utcnow())."""
        sources = []
        for model in self.concrete_models:
            sources += model.association_tables + model.body_lines + model.method_sources
        return ['datetime'] + self._used(sources, ['decimal', 'typing', 'uuid'])

    @property
    def schemas_imports(self):
        """Standard modules used by schemas.py ('typing' and 'uuid' are always used by ObjectRef)."""
        sources = []
        for model in self.api_models:
            sources += [f.create_declaration for f in model.create_fields]
            sources += [f.update_declaration for f in model.update_fields] + model.read_lines
        return self._used(sources, ['datetime', 'decimal'])

    @property
    def initial_migration(self):
        """The tables of the application as the operations of its first Alembic revision."""
        return InitialMigration(self)

    @property
    def uses_enums(self):
        return bool(self.choices)

    # ------------------------------------------------------------- security
    @property
    def roles_source(self):
        return format_literal(self.role_data)

    @property
    def permissions_source(self):
        return format_literal(self.permission_data)


def template_context(project):
    """Variables available to the templates of the fastapi scaffold."""
    app = FastApiApp(project)
    return {'app': app, 'file_expansions': app.file_expansions}
