# -*- coding: utf-8 -*-
"""The REST API contract shared by the API backends (FastAPI, Spring Boot) and the React frontend.

Every API backend exposes the same endpoints, JSON field names and error format, so the same frontend
(and the same kind of tests) works with any of them:

* ``/api/<models>`` (plural, kebab-case): list (``offset``/``limit`` -> ``{"items", "total"}``), create
  (POST, 201), and ``/api/<models>/<pk>``: read, update (PATCH, only the fields sent), delete (204);
* fields in snake_case; foreign keys written as ``<name>_id`` and read as ``<name>_id`` plus
  ``<name>: {"pk", "label"}``; many-to-many written as ``<singular>_ids`` and read as a list of references;
* errors: ``{"detail": "message"}``, or ``{"detail": [{"loc": ["body", "<field>"], "msg": "..."}]}`` for
  invalid data (422); 401 not signed in, 403 not allowed, 404 unknown object, 409 constraint violated;
* authentication: ``/api/auth/login``, ``/logout``, ``/me``, ``/password``; users (``/api/users``), roles
  (``/api/roles``) and audit log (``/api/audit``) for administrators. Requests that change data send the
  session's CSRF token in the ``X-CSRF-Token`` header.

This module holds the decisions of that contract; the backends only render them in their language.
"""

from .schema import Default, Entity, Field, Schema, pluralize, singularize

#: Field type -> kind of value in the API and in the forms of the frontend.
KINDS = {
    'CharField': 'string', 'TextField': 'text', 'SlugField': 'string', 'EmailField': 'email', 'URLField': 'url',
    'GenericIPAddressField': 'string', 'FileField': 'string', 'ImageField': 'string', 'FilePathField': 'string',
    'IntegerField': 'integer', 'AutoField': 'integer', 'SmallIntegerField': 'integer', 'SmallAutoField': 'integer',
    'BigIntegerField': 'integer', 'BigAutoField': 'integer', 'PositiveIntegerField': 'integer',
    'PositiveSmallIntegerField': 'integer', 'PositiveBigIntegerField': 'integer', 'BooleanField': 'boolean',
    'FloatField': 'number', 'DecimalField': 'decimal', 'DateField': 'date', 'DateTimeField': 'datetime',
    'TimeField': 'time', 'DurationField': 'duration', 'UUIDField': 'uuid', 'JSONField': 'json',
    'BinaryField': 'binary',
}
#: Field types whose values are text.
TEXT_TYPES = frozenset(['CharField', 'TextField', 'SlugField', 'EmailField', 'URLField', 'GenericIPAddressField',
                        'FileField', 'ImageField', 'FilePathField'])
#: Default max_length of the string types (Django's defaults).
DEFAULT_LENGTHS = {'CharField': 255, 'SlugField': 50, 'EmailField': 254, 'URLField': 200, 'FileField': 100,
                   'ImageField': 100, 'FilePathField': 100, 'GenericIPAddressField': 39}
POSITIVE_FIELDS = frozenset(['PositiveIntegerField', 'PositiveSmallIntegerField', 'PositiveBigIntegerField'])
#: Fields without an API representation.
NOT_IN_API = frozenset(['BinaryField'])
#: Resources of the API that belong to the application itself (authentication, users, audit log).
RESERVED_PATHS = frozenset(['auth', 'users', 'roles', 'audit', 'health', 'docs'])
#: SQL ON DELETE rule of each on_delete option.
ON_DELETE_SQL = {'CASCADE': 'CASCADE', 'SET_NULL': 'SET NULL', 'PROTECT': 'RESTRICT', 'RESTRICT': 'RESTRICT',
                 'SET_DEFAULT': 'SET DEFAULT', 'DO_NOTHING': None}


class ApiField(Field):
    """Field as seen through the API."""

    @property
    def in_api(self):
        return self.field_class not in NOT_IN_API

    @property
    def kind(self):
        """Kind of value: 'string', 'integer', 'enum', 'ref', 'refs'..."""
        if self.is_many_to_many:
            return 'refs'
        if self.is_foreign_key:
            return 'ref'
        if self.has_choices:
            return 'enum'
        return KINDS[self.field_class]

    @property
    def is_text(self):
        return self.field_class in TEXT_TYPES and not self.has_choices

    @property
    def max_length(self):
        """Maximum length of text values (None for unlimited text)."""
        if self.has_choices:
            return self.choices.max_length
        if self.field_class in TEXT_TYPES and self.field_class != 'TextField':
            return self.values.get('max_length', DEFAULT_LENGTHS.get(self.field_class, 255))
        return None

    @property
    def max_digits(self):
        return self.values.get('max_digits', 10)

    @property
    def decimal_places(self):
        return self.values.get('decimal_places', 2)

    @property
    def is_positive(self):
        return self.field_class in POSITIVE_FIELDS

    @property
    def is_list_json(self):
        """Multi-valued attribute stored as a JSON list."""
        return self.field_class == 'JSONField' and self.default is not None and self.default.kind == Default.LIST

    @property
    def column_name(self):
        """Attribute/column holding the value: '<name>_id' for foreign keys."""
        return self.name + '_id' if self.is_foreign_key else self.name

    @property
    def write_name(self):
        """Name of the field in the bodies of POST/PATCH requests."""
        if self.is_foreign_key:
            return self.name + '_id'
        if self.is_many_to_many:
            return singularize(self.name) + '_ids'  # 'authors' -> 'author_ids'
        return self.name

    @property
    def is_required_on_create(self):
        """Whether creating an object requires a value."""
        if self.is_many_to_many:
            return not self.is_blank
        if self.is_nullable or self.default is not None:
            return False
        if self.is_blank and self.field_class in TEXT_TYPES:
            return False  # optional text: empty string
        return True

    @property
    def has_empty_text_default(self):
        """Optional text that isn't nullable: stored as an empty string when not given."""
        return self.is_blank and not self.is_nullable and self.field_class in TEXT_TYPES and self.default is None

    @property
    def on_delete_sql(self):
        return ON_DELETE_SQL.get(self.values.get('on_delete', 'PROTECT'))


class ApiEntity(Entity):
    """Entity as seen through the API (and its table, the same for every backend)."""

    @property
    def table_name(self):
        return self.meta('db_table') or self.schema.safe_table_name(self.snake_name, self)

    @property
    def url_path(self):
        """Resource name: '/api/<url_path>' (names used by the application itself get an 'app-' prefix)."""
        path = pluralize(self.snake_name).replace('_', '-')
        if path in RESERVED_PATHS:
            path = 'app-' + path
        return path

    @property
    def title(self):
        return self.verbose_name[:1].upper() + self.verbose_name[1:]

    @property
    def title_plural(self):
        return self.verbose_name_plural[:1].upper() + self.verbose_name_plural[1:]

    # ---------------------------------------------------------- hierarchy/pk
    @property
    def root(self):
        """Root of the table hierarchy (joined table inheritance)."""
        entity = self
        while entity.concrete_parent is not None:
            entity = entity.concrete_parent
        return entity

    @property
    def concrete_children(self):
        return [e for e in self.schema.models if e.concrete_parent is self]

    @property
    def is_polymorphic(self):
        return self.root is not self or bool(self.concrete_children)

    @property
    def pk_field(self):
        """Explicit primary key field of the hierarchy, or None for the automatic 'id'."""
        return self.root.primary_key

    @property
    def pk_name(self):
        return self.pk_field.name if self.pk_field is not None else 'id'

    @property
    def pk_kind(self):
        """'int', 'uuid' or 'str'."""
        key = self.pk_field
        if key is None or KINDS.get(key.field_class) == 'integer':
            return 'int'
        return 'uuid' if key.field_class == 'UUIDField' else 'str'

    @property
    def pk_is_auto(self):
        return self.pk_field is None or self.pk_field.is_auto

    @property
    def discriminator(self):
        """Name of the column telling the class of each row (root of polymorphic hierarchies)."""
        names = set(f.name for e in self.schema.models if e.root is self for f in e.all_fields)
        return 'entity_type' if 'entity_type' not in names else 'polymorphic_entity_type'

    def association_table(self, field):
        """(table name, owner column, target column) of a many-to-many field declared in this entity."""
        table = '%s_%s' % (self.table_name, field.name)
        if field.is_self_reference or field.target is self:
            return table, 'from_%s_id' % self.snake_name, 'to_%s_id' % self.snake_name
        return table, '%s_id' % self.snake_name, '%s_id' % field.target.snake_name

    @property
    def ordering_fields(self):
        """[(field, descending)] of the list endpoint (empty: by primary key)."""
        names = self.meta('ordering') or []
        if not names:
            for ancestor in self.ancestors:
                names = ancestor.meta('ordering') or []
                if names:
                    break
        available = dict((f.name, f) for f in self.all_fields)
        result = []
        for name in names:
            field = available.get(name.lstrip('-'))
            if field is not None and not field.is_many_to_many:
                result.append((field, name.startswith('-')))
        return result

    # ---------------------------------------------------------------- fields
    @property
    def api_fields(self):
        return [f for f in self.all_fields if f.in_api]

    @property
    def create_fields(self):
        return [f for f in self.api_fields if f.is_editable]

    @property
    def update_fields(self):
        return [f for f in self.create_fields if not f.is_primary_key]

    @property
    def many_to_many_fields(self):
        return [f for f in self.api_fields if f.is_many_to_many]


class ApiSchema(Schema):
    """Schema of an API backend."""

    entity_class = ApiEntity
    field_class = ApiField

    @property
    def title(self):
        return self.project.name

    @property
    def api_models(self):
        """Entities with endpoints: every concrete one (the frontend needs them for the relationships)."""
        return self.concrete_models

    # ------------------------------------------------------------ test data
    @staticmethod
    def sample_options(field):
        options = {}
        if field.has_choices:
            options['choices'] = [value for _, value, _ in field.choices.members]
        elif 'max_length' in field.values:
            options['max_length'] = field.values['max_length']
        if field.field_class == 'DecimalField':
            options['max_digits'] = field.max_digits
            options['decimal_places'] = field.decimal_places
        return options

    @property
    def test_spec_data(self):
        """Description of the endpoints used by the generated tests (plain Python data)."""
        specs = {}
        for entity in self.api_models:
            fields, refs, update = [], [], None
            for field in entity.create_fields:
                if field.is_relation:
                    refs.append((field.write_name, field.target.url_path, field.is_required_on_create,
                                 field.is_many_to_many))
                    continue
                kind = field.kind
                options = self.sample_options(field)
                fields.append((field.write_name, kind, field.is_required_on_create, options))
                if update is None and not field.is_primary_key and field.values.get('unique') is not True:
                    update = (field.write_name, kind, options)
            specs[entity.url_path] = {'pk': entity.pk_name, 'pk_type': entity.pk_kind, 'fields': fields,
                                      'refs': refs, 'update': update}
        return specs

    @property
    def permission_data(self):
        """{resource: {action: (roles)}} of the API resources."""
        return dict((entity.url_path, dict((action, tuple(roles)) for action, roles in entity.permissions.items()))
                    for entity in self.api_models)

    @property
    def role_data(self):
        return [(role.name, role.label, role.description) for role in self.access.roles]
