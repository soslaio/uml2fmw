# -*- coding: utf-8 -*-
"""Framework-independent relational schema built from a UML :class:`~uml2fmw.models.Project`.

All the decisions needed to turn a class model into database tables are taken
here, once, and shared by the framework adapters (Django, FastAPI/SQLAlchemy,
React): type of each field, options, primary keys, placement of the foreign
keys, names, abstract classes, clashes...

The vocabulary used for field types is the one of Django's model fields
(``CharField``, ``ForeignKey``...), a well-known relational type system that
the other adapters translate from. Field options are kept as Python values
(``{'max_length': 200, 'null': True, 'default': Default(...)}``); each adapter
renders them in its own syntax.

See ``docs/mapping.md`` for the rules.
"""

import builtins
import decimal
import keyword
import logging
import re

from ..utils import humanize, identifier, parse_bool, parse_int, pascal_case, snake_case

logger = logging.getLogger(__name__)

#: Normalized UML/XMI/SQLAlchemy type name -> field type.
TYPE_MAP = {
    'string': 'CharField', 'str': 'CharField', 'varchar': 'CharField', 'char': 'CharField',
    'character': 'CharField', 'nvarchar': 'CharField', 'unicode': 'CharField',
    'text': 'TextField', 'longtext': 'TextField', 'clob': 'TextField', 'memo': 'TextField',
    'unicodetext': 'TextField',
    'integer': 'IntegerField', 'int': 'IntegerField', 'int32': 'IntegerField',
    'short': 'SmallIntegerField', 'smallint': 'SmallIntegerField', 'smallinteger': 'SmallIntegerField',
    'byte': 'SmallIntegerField', 'int16': 'SmallIntegerField',
    'long': 'BigIntegerField', 'bigint': 'BigIntegerField', 'biginteger': 'BigIntegerField',
    'int64': 'BigIntegerField',
    'unlimitednatural': 'PositiveIntegerField', 'natural': 'PositiveIntegerField',
    'positiveinteger': 'PositiveIntegerField', 'uint': 'PositiveIntegerField',
    'boolean': 'BooleanField', 'bool': 'BooleanField',
    'real': 'FloatField', 'float': 'FloatField', 'double': 'FloatField',
    'decimal': 'DecimalField', 'numeric': 'DecimalField', 'money': 'DecimalField', 'currency': 'DecimalField',
    'bigdecimal': 'DecimalField',
    'date': 'DateField', 'localdate': 'DateField',
    'datetime': 'DateTimeField', 'timestamp': 'DateTimeField', 'localdatetime': 'DateTimeField',
    'instant': 'DateTimeField', 'zoneddatetime': 'DateTimeField',
    'time': 'TimeField', 'localtime': 'TimeField',
    'duration': 'DurationField', 'timedelta': 'DurationField', 'interval': 'DurationField',
    'email': 'EmailField', 'url': 'URLField', 'uri': 'URLField', 'slug': 'SlugField',
    'uuid': 'UUIDField', 'guid': 'UUIDField',
    'file': 'FileField', 'filedata': 'FileField', 'image': 'ImageField',
    'json': 'JSONField', 'dict': 'JSONField', 'map': 'JSONField', 'object': 'JSONField',
    'binary': 'BinaryField', 'bytes': 'BinaryField', 'bytearray': 'BinaryField', 'blob': 'BinaryField',
    'largebinary': 'BinaryField',
    'ipaddress': 'GenericIPAddressField', 'ip': 'GenericIPAddressField',
}

#: Field types that can be chosen with the 'field_type' tagged value or a stereotype.
FIELD_CLASSES = frozenset([
    'AutoField', 'BigAutoField', 'SmallAutoField', 'BigIntegerField', 'BinaryField', 'BooleanField',
    'CharField', 'DateField', 'DateTimeField', 'DecimalField', 'DurationField', 'EmailField', 'FileField',
    'FilePathField', 'FloatField', 'GenericIPAddressField', 'ImageField', 'IntegerField', 'JSONField',
    'PositiveBigIntegerField', 'PositiveIntegerField', 'PositiveSmallIntegerField', 'SlugField',
    'SmallIntegerField', 'TextField', 'TimeField', 'URLField', 'UUIDField',
])
STRING_FIELDS = frozenset(['CharField', 'TextField', 'EmailField', 'URLField', 'SlugField', 'FilePathField',
                           'GenericIPAddressField'])
INTEGER_FIELDS = frozenset(['IntegerField', 'SmallIntegerField', 'BigIntegerField', 'PositiveIntegerField',
                            'PositiveSmallIntegerField', 'PositiveBigIntegerField'])
AUTO_FIELDS = {'BigIntegerField': 'BigAutoField', 'SmallIntegerField': 'SmallAutoField',
               'PositiveBigIntegerField': 'BigAutoField', 'PositiveSmallIntegerField': 'SmallAutoField'}
AUTO_FIELD_CLASSES = frozenset(['AutoField', 'BigAutoField', 'SmallAutoField'])
MAX_LENGTH_FIELDS = frozenset(['CharField', 'EmailField', 'URLField', 'SlugField', 'FileField', 'ImageField',
                               'FilePathField'])
DATE_FIELDS = frozenset(['DateField', 'DateTimeField', 'TimeField'])
RELATION_FIELDS = frozenset(['ForeignKey', 'OneToOneField', 'ManyToManyField'])
ON_DELETE = frozenset(['CASCADE', 'PROTECT', 'RESTRICT', 'SET_NULL', 'SET_DEFAULT', 'DO_NOTHING'])
# Default values meaning "the current date/time".
NOW_VALUES = frozenset(['now', 'today', 'current_timestamp', 'current_date', 'sysdate'])

#: Tagged values copied as field options, with the type of their value.
BOOL_OPTIONS = ('null', 'blank', 'unique', 'db_index', 'primary_key', 'editable', 'auto_now', 'auto_now_add',
                'symmetrical', 'db_constraint')
INT_OPTIONS = ('max_length', 'max_digits', 'decimal_places')
STR_OPTIONS = ('verbose_name', 'help_text', 'db_column', 'db_comment', 'upload_to', 'related_name',
               'related_query_name', 'db_table')
#: Tagged value aliases (SQLAlchemy/colander style names, as found in models written for other tools).
ALIASES = {'nullable': 'null', 'title': 'verbose_name', 'description': 'help_text', 'index': 'db_index'}
#: Field names preferred to represent an object (``__str__``, labels).
STR_FIELD_NAMES = ('name', 'title', 'full_name', 'nome', 'titulo', 'label', 'description', 'descricao', 'code',
                   'codigo', 'username', 'email')
#: Names that can't be used for fields: they would hide methods/attributes of Django models or
#: SQLAlchemy declarative classes. (Pydantic v1 method names such as 'copy' or 'json' are allowed:
#: shadowing them only produces a warning, silenced in the generated FastAPI schemas.)
RESERVED_FIELD_NAMES = frozenset([
    'pk', 'objects', 'check', 'save', 'delete', 'clean', 'clean_fields', 'full_clean', 'validate_unique',
    'validate_constraints', 'refresh_from_db', 'from_db', 'save_base', 'serializable_value', 'get_deferred_fields',
    'prepare_database_save', 'asave', 'adelete', 'arefresh_from_db', 'unique_error_message', 'date_error_message',
    'metadata', 'registry',
])
#: Names of the generated modules' globals (and builtins) and of the security classes of the generated
#: applications (users, sessions, audit log) that classes must not use.
RESERVED_CLASS_NAMES = frozenset([
    'models', 'decimal', 'uuid', 'datetime', 'timezone', 'typing', 'enum', 'enums', 'sa', 'Mapped',
    'mapped_column', 'relationship', 'database', 'schemas',
    'UserAccount', 'UserRole', 'UserSession', 'LoginAttempt', 'AuditLogEntry', 'ObjectRef', 'Paginated',
]) | frozenset(dir(builtins))
#: Tables created by the generated applications themselves (users, sessions, audit, migrations).
RESERVED_TABLES = frozenset([
    'auth_user', 'auth_group', 'auth_permission', 'auth_user_groups', 'auth_user_user_permissions',
    'auth_group_permissions', 'auth_user_role', 'auth_session', 'auth_login_attempt', 'audit_log',
    'django_session', 'django_migrations', 'django_content_type', 'django_admin_log', 'alembic_version',
    'flyway_schema_history',
])


# ---------------------------------------------------------------------- helpers
def normalize_type(name):
    """Split a type such as 'String(50)' or 'Numeric(10, 2)' into ('string', ['50']) / ('numeric', ['10', '2'])."""
    if not name:
        return '', []
    match = re.match(r'^\s*([\w.:]+)\s*(?:\((.*)\))?\s*$', name)
    if not match:
        return re.sub(r'[^a-z0-9]', '', name.lower()), []
    base = match.group(1).split('.')[-1].split(':')[-1]
    args = [a.strip() for a in (match.group(2) or '').split(',') if a.strip()]
    return re.sub(r'[^a-z0-9]', '', base.lower()), args


def field_name(name):
    """Valid field name for a UML attribute/role name ('firstName' -> 'first_name')."""
    result = snake_case(name) or 'field'
    result = re.sub(r'_+', '_', result).strip('_') or 'field'
    if result[0].isdigit():
        result = 'f_' + result
    if keyword.iskeyword(result) or result in RESERVED_FIELD_NAMES:
        result += '_field'  # Django doesn't allow field names ending with '_'.
    return result


def class_name(name, used, suffix='Model', on_clash='number'):
    """Valid, unique (case-insensitive, as Django requires) class name for a UML class/enumeration.

    Python keywords and names reserved by the generated modules are capitalized ('models' -> 'Models') or
    suffixed. Names already used get a number ('Item2') or, with ``on_clash='suffix'``, the suffix.
    """
    result = name if re.match(r'^[A-Za-z_][A-Za-z0-9_]*$', name or '') else pascal_case(name)
    if keyword.iskeyword(result) or result in RESERVED_CLASS_NAMES:
        capitalized = pascal_case(result)
        result = capitalized if capitalized not in RESERVED_CLASS_NAMES else result + suffix
    result = identifier(result, suffix)
    candidate, counter = result, 2
    if candidate.lower() in used and on_clash == 'suffix':
        candidate = result + suffix
    while candidate.lower() in used:
        candidate = '%s%d' % (result, counter)
        counter += 1
    used.add(candidate.lower())
    return candidate


def pluralize(word):
    """Naive English plural, used to name many-valued relationships without a role name."""
    if re.search(r'[^aeiou]y$', word):
        return word[:-1] + 'ies'
    if re.search(r'(s|x|z|ch|sh)$', word):
        return word + 'es'
    return word + 's'


def singularize(word):
    """Naive English singular ('authors' -> 'author', 'categories' -> 'category', 'addresses' -> 'address')."""
    if re.search(r'[^aeiou]ies$', word):
        return word[:-3] + 'y'
    if re.search(r'(sses|xes|zes|ches|shes)$', word):
        return word[:-2]
    if word.endswith('s') and not word.endswith(('ss', 'us', 'is')):
        return word[:-1]
    return word


def format_literal(value, indent=0, width=115):
    """Python source of nested dicts/lists/tuples, one item per line (PEP 8 friendly)."""
    pad, inner = ' ' * indent, ' ' * (indent + 4)
    if isinstance(value, dict) and value:
        items = ''.join('%s%r: %s,\n' % (inner, k, format_literal(v, indent + 4, width))
                        for k, v in sorted(value.items()))
        return '{\n%s%s}' % (items, pad)
    if isinstance(value, list) and value:
        items = ''.join('%s%s,\n' % (inner, format_literal(v, indent + 4, width)) for v in value)
        return '[\n%s%s]' % (items, pad)
    text = repr(value)
    if len(text) + indent + 2 > width and isinstance(value, tuple):
        items = ''.join('%s%s,\n' % (inner, format_literal(v, indent + 4, width)) for v in value)
        return '(\n%s%s)' % (items, pad)
    if len(text) + indent + 2 > width and isinstance(value, dict):
        items = ''.join('%s%r: %s,\n' % (inner, k, format_literal(v, indent + 4, width)) for k, v in value.items())
        return '{\n%s%s}' % (items, pad)
    return text


# ------------------------------------------------------------------ elements
class Default(object):
    """Default value of a field, independent of the target language."""

    VALUE = 'value'      # Python literal (bool, int, float, str)
    DECIMAL = 'decimal'  # Decimal number, kept as text
    ENUM = 'enum'        # Member of an enumeration
    NOW = 'now'          # Current date and time
    TODAY = 'today'      # Current date
    UUID4 = 'uuid4'      # New random UUID
    LIST = 'list'        # New empty list

    def __init__(self, kind, value=None, choices=None, constant=None):
        self.kind = kind
        self.value = value
        self.choices = choices
        self.constant = constant

    def __repr__(self):
        return '<Default %s %r>' % (self.kind, self.value if self.kind != self.ENUM else self.constant)

    @property
    def is_callable(self):
        return self.kind in (self.NOW, self.TODAY, self.UUID4, self.LIST)

    @property
    def json_value(self):
        """Value as sent/received in JSON (None for dynamic defaults)."""
        if self.kind == self.VALUE:
            return self.value
        if self.kind == self.DECIMAL:
            return self.value
        if self.kind == self.ENUM:
            return self.choices.value_of(self.constant)
        if self.kind == self.LIST:
            return []
        return None


class Choices(object):
    """Choices generated from a UML enumeration."""

    def __init__(self, enumeration, name):
        self.enumeration = enumeration
        self.name = name
        self.members = []  # (constant, value, label)
        used = set()
        for index, literal in enumerate(enumeration.literals, 1):
            constant = snake_case(literal.name).upper() or 'VALUE_%d' % index
            if constant[0].isdigit():
                constant = 'VALUE_' + constant
            while constant in used:
                constant += '_'
            used.add(constant)
            self.members.append((constant, literal.name, humanize(literal.name) or literal.name))

    def __repr__(self):
        return '<%s %s>' % (type(self).__name__, self.name)

    @property
    def max_length(self):
        return max([len(value) for _, value, _ in self.members] or [1])

    def constant(self, literal_name):
        for constant, value, _ in self.members:
            if value == literal_name:
                return constant
        return None

    def value_of(self, constant):
        for member_constant, value, _ in self.members:
            if member_constant == constant:
                return value
        return None

    @property
    def documentation(self):
        return self.enumeration.documentation


class Field(object):
    """A field (column or relationship) of an entity."""

    def __init__(self, name, field_class, values=None, comment='', is_relation=False, target=None, origin=None):
        self.name = name
        self.field_class = field_class
        self.values = dict(values or {})  # option name -> Python value
        self.comment = comment
        self.is_relation = is_relation
        self.target = target                # Entity referenced by relationships
        self.origin = origin                # Attribute or Association it comes from
        self.owner = None                   # Entity that declares the field

    def __repr__(self):
        return '<%s %s.%s %s>' % (type(self).__name__, self.owner.name if self.owner else '?', self.name,
                                  self.field_class)

    @property
    def is_many_to_many(self):
        return self.field_class == 'ManyToManyField'

    @property
    def is_foreign_key(self):
        """Foreign key or one-to-one: the field has a database column."""
        return self.field_class in ('ForeignKey', 'OneToOneField')

    @property
    def is_primary_key(self):
        return self.values.get('primary_key') is True

    @property
    def is_auto(self):
        return self.field_class in AUTO_FIELD_CLASSES

    @property
    def choices(self):
        return self.values.get('choices')

    @property
    def has_choices(self):
        return 'choices' in self.values

    @property
    def default(self):
        return self.values.get('default')

    @property
    def is_nullable(self):
        return self.values.get('null') is True

    @property
    def is_blank(self):
        return self.values.get('blank') is True

    @property
    def is_self_reference(self):
        return self.is_relation and self.target is self.owner

    @property
    def is_editable(self):
        """Whether users can set the value (in forms/APIs)."""
        return not (self.is_auto or self.values.get('editable') is False or self.values.get('auto_now') is True
                    or self.values.get('auto_now_add') is True)

    @property
    def verbose_name(self):
        return self.values.get('verbose_name') or humanize(self.name)

    @property
    def help_text(self):
        return self.values.get('help_text', '')


class Entity(object):
    """A model/table generated from a UML class."""

    def __init__(self, classe, name):
        self.classe = classe
        self.name = name
        self.parents = []
        self.fields = []
        self.meta_values = []      # (option, Python value)
        self.is_abstract = False
        self.str_field = None      # Name of the field representing the object (None: inherited or fallback)
        self.str_is_fallback = False
        self.methods = []          # Operations of the class that become methods (see mapping/operations.py)
        self.schema = None

    def __repr__(self):
        return '<%s %s>' % (type(self).__name__, self.name)

    def add_field(self, field):
        field.owner = self
        self.fields.append(field)

    @property
    def snake_name(self):
        return snake_case(self.name) or self.name.lower()

    @property
    def verbose_name(self):
        return self.meta('verbose_name') or humanize(self.name).lower()

    @property
    def verbose_name_plural(self):
        return self.meta('verbose_name_plural') or self.verbose_name + 's'

    def meta(self, option, default=None):
        return next((value for key, value in self.meta_values if key == option), default)

    @property
    def ordering_names(self):
        """Names of the fields the objects are ordered by: the own ``ordering``, else the nearest ancestor's."""
        for entity in [self] + self.ancestors:
            names = dict(entity.meta_values).get('ordering')
            if names:
                return list(names)
        return []

    @property
    def ancestors(self):
        result = []
        for parent in self.parents:
            result.extend(a for a in [parent] + parent.ancestors if a not in result)
        return result

    @property
    def has_concrete_ancestor(self):
        return any(not a.is_abstract for a in self.ancestors)

    @property
    def concrete_parent(self):
        """First concrete parent (multi-table inheritance), or None."""
        return next((p for p in self.parents if not p.is_abstract), None)

    @property
    def all_fields(self):
        """Own and inherited fields."""
        fields = []
        for ancestor in reversed(self.ancestors):
            fields.extend(f for f in ancestor.fields if f not in fields)
        return fields + self.fields

    @property
    def table_fields(self):
        """Fields stored in this entity's table: own fields plus those of abstract ancestors."""
        inherited = []
        pending = list(self.parents)
        while pending:
            parent = pending.pop(0)
            if parent.is_abstract:
                inherited = [f for f in parent.fields if f not in inherited] + inherited
                pending.extend(parent.parents)
        return inherited + list(self.fields)

    def field_names(self, inherited=True):
        return set(f.name for f in (self.all_fields if inherited else self.fields))

    @property
    def primary_key(self):
        """Explicit primary key field (own or inherited), or None when an automatic 'id' is used."""
        return next((f for f in self.all_fields if f.is_primary_key), None)

    @property
    def has_primary_key(self):
        return self.primary_key is not None

    @property
    def permissions(self):
        """{action: [roles]} allowed on this entity (see :mod:`uml2fmw.mapping.security`)."""
        return self.schema.access.permissions(self)

    @property
    def representation_field(self):
        """Name of the field that represents the objects (own or inherited), or None."""
        for entity in [self] + self.ancestors:
            if entity.str_field:
                return entity.str_field
        return None


class Schema(object):
    """Relational schema of a project. Subclasses choose the classes used for entities, fields and choices."""

    entity_class = Entity
    field_class = Field
    choices_class = Choices

    def __init__(self, project):
        self.project = project
        self.label = project.package
        self.verbose_name = project.name
        self.warnings = []
        self._table_warnings = set()
        self.models = []
        self.choices = []
        self._by_class_id = {}
        self._choices_by_id = {}
        self._build()

    # -------------------------------------------------------------- utilities
    def warn(self, message, *args):
        message = message % args if args else message
        self.warnings.append(message)
        logger.warning(message)

    @property
    def concrete_models(self):
        return [m for m in self.models if not m.is_abstract]

    @property
    def view_models(self):
        """Models with pages/endpoints: the 'view_class' classes, or every concrete model if none is marked."""
        marked = [m for m in self.concrete_models if m.classe.is_view_class]
        return marked or self.concrete_models

    @property
    def permission_table(self):
        """Markdown table of the roles allowed to view/create/update/delete each concrete model (READMEs)."""
        lines = ['| Model | View | Create | Update | Delete |', '| --- | --- | --- | --- | --- |']
        for model in self.concrete_models:
            permissions = model.permissions
            lines.append('| %s | %s |' % (model.name, ' | '.join(
                ', '.join(permissions[action]) for action in ('view', 'create', 'update', 'delete'))))
        return '\n'.join(lines)

    @property
    def role_table(self):
        """Markdown table of the roles (READMEs)."""
        lines = ['| Role | Description |', '| --- | --- |']
        lines.extend('| `%s` | %s |' % (role.name, role.description or role.label) for role in self.access.roles)
        return '\n'.join(lines)

    def new_field(self, *args, **kwargs):
        return self.field_class(*args, **kwargs)

    # ----------------------------------------------------------------- build
    def _build(self):
        used_names = set(c.name.lower() for c in self.project.classes)
        for enumeration in self.project.enumerations:
            choices = self.choices_class(enumeration, class_name(enumeration.name, used_names, 'Choices', 'suffix'))
            self.choices.append(choices)
            self._choices_by_id[enumeration.id] = choices

        used_names = set(c.name.lower() for c in self.choices)
        for classe in self.project.classes:  # already ordered: parents first
            name = class_name(classe.name, used_names)
            if name != classe.name:
                self.warn('Class "%s" generated as model "%s".', classe.name, name)
            model = self.entity_class(classe, name)
            model.schema = self
            self._by_class_id[classe.id] = model
            self.models.append(model)

        for model in self.models:
            model.parents = [self._by_class_id[p.id] for p in model.classe.parents if p.id in self._by_class_id]
            if len([p for p in model.classe.parents]) > 1:
                self.warn('Class "%s" has multiple parents; this only works well when at most one of them is '
                          'concrete.', model.name)

        relations = self._relation_fields()
        targets = set(id(f.target) for _, f in relations)
        for model in self.models:  # parents come first, so their abstractness is already known
            if model.classe.is_abstract:
                if id(model) in targets:
                    self.warn('Abstract class "%s" is referenced by a relationship, so it is generated as a '
                              'concrete model (relationships need a table to point to).', model.name)
                elif any(not p.is_abstract for p in model.parents):
                    self.warn('Abstract class "%s" specializes a concrete class; generated as concrete.',
                              model.name)
                else:
                    model.is_abstract = True

        for model in self.models:
            columns = set(f.name + '_id' for owner, f in relations if owner is model and not f.is_many_to_many)
            self._plain_fields(model, columns)
        for owner, field in relations:
            field.name = self._unique_name(owner, field.name)
            owner.add_field(field)
        self._fix_abstract_related_names()
        self._resolve_reverse_clashes()
        for model in self.models:
            self._meta(model)
            self._str(model)
        from .operations import plan_methods
        for model in self.models:  # parents come first: a child class compares its methods with theirs
            model.methods = plan_methods(model)
        from .security import AccessControl
        self.access = AccessControl(self)

    def safe_table_name(self, name, model):
        """``name`` unless it is a table of the generated application itself (users, audit...)."""
        if name.lower() in RESERVED_TABLES:
            renamed = name + '_data'
            if (model.name, name) not in self._table_warnings:
                self._table_warnings.add((model.name, name))
                self.warn('Table "%s" of "%s" is used by the generated application; "%s" is used instead.', name,
                          model.name, renamed)
            return renamed
        return name

    def _unique_name(self, model, name):
        taken = model.field_names() | set(f.name for m in self.models if model in m.ancestors for f in m.fields)
        if name not in taken:
            return name
        counter = 2
        while '%s_%d' % (name, counter) in taken:
            counter += 1
        self.warn('Field "%s.%s" already exists; renamed to "%s_%d".', model.name, name, name, counter)
        return '%s_%d' % (name, counter)

    # ----------------------------------------------------------- tagged values
    @staticmethod
    def _tag(element, *names):
        for name in names:
            value = element.tagged_values.value(name)
            if value not in (None, ''):
                return value
        return None

    def _values_from_tags(self, owner, element, field_class, values):
        """Copy the supported tagged values of ``element`` to the field ``values``."""
        for tv in element.tagged_values:
            name = ALIASES.get(tv.name, tv.name)
            if name in BOOL_OPTIONS:
                value = parse_bool(tv.value)
                if value is None:
                    self.warn('Tagged value "%s" of "%s.%s" should be true/false.', tv.name, owner, element.name)
                    continue
                values[name] = value
                if name == 'null' and value and tv.name == 'nullable' and field_class not in STRING_FIELDS:
                    values.setdefault('blank', True)
            elif name in INT_OPTIONS:
                value = parse_int(tv.value)
                if value is None:
                    self.warn('Tagged value "%s" of "%s.%s" should be an integer.', tv.name, owner, element.name)
                    continue
                values[name] = value
            elif name in STR_OPTIONS:
                values[name] = str(tv.value)
        return values

    def _field_class_override(self, model, attribute):
        tagged = self._tag(attribute, 'field_type', 'django_field')
        if tagged:
            name = tagged.split('.')[-1]
            if name in FIELD_CLASSES:
                return name
            self.warn('Unknown field type "%s" for "%s.%s"; ignored.', tagged, model.name, attribute.name)
        # A stereotype named after a Django field class, e.g. <<EmailField>>.
        for stereotype in attribute.stereotypes:
            if stereotype.name in FIELD_CLASSES:
                return stereotype.name
        return None

    # ------------------------------------------------------------ plain fields
    def _plain_fields(self, model, relation_columns=()):
        inherited = set(f.name for a in model.ancestors for f in a.fields)
        for attribute in model.classe.attributes.plain_attributes:
            if attribute.is_static or attribute.is_derived:
                logger.info('Skipping static/derived attribute "%s.%s".', model.name, attribute.name)
                continue
            field = self._plain_field(model, attribute)
            if field is None:
                continue
            if field.name in relation_columns:
                self.warn('Attribute "%s.%s" is the database column of a relationship; skipped (the '
                          'relationship creates it).', model.name, attribute.name)
                continue
            if field.name in inherited:
                self.warn('Attribute "%s.%s" redefines an inherited field; skipped.', model.name, attribute.name)
                continue
            if field.name in model.field_names(inherited=False):
                self.warn('Duplicated field "%s.%s"; skipped.', model.name, field.name)
                continue
            model.add_field(field)

    def _plain_field(self, model, attribute):
        name = field_name(attribute.name)
        values = {}
        comment = ''
        choices = None
        base, args = normalize_type(attribute.attr_type)

        override = self._field_class_override(model, attribute)
        if attribute.type_kind == 'enumeration' and attribute.type_id in self._choices_by_id:
            choices = self._choices_by_id[attribute.type_id]
        elif attribute.type_kind in (None, 'primitive') and attribute.attr_type:
            choices = next((c for c in self.choices if c.enumeration.name == attribute.attr_type), None)

        if override:
            field_class = override
        elif choices is not None:
            field_class = 'CharField'
            values['max_length'] = choices.max_length
            values['choices'] = choices
        elif attribute.type_kind == 'datatype':
            field_class = 'JSONField'
            comment = 'structured data type %s' % attribute.attr_type
        elif base in TYPE_MAP:
            field_class = TYPE_MAP[base]
        else:
            field_class = 'CharField'
            if attribute.attr_type:
                self.warn('Unknown type "%s" of "%s.%s"; using CharField.', attribute.attr_type, model.name,
                          attribute.name)
            else:
                self.warn('Attribute "%s.%s" has no type; using CharField.', model.name, attribute.name)

        # Arguments in the type name: String(50), Numeric(10, 2).
        if field_class in MAX_LENGTH_FIELDS and args and parse_int(args[0]):
            values['max_length'] = parse_int(args[0])
        if field_class == 'DecimalField' and len(args) >= 1 and parse_int(args[0]):
            values['max_digits'] = parse_int(args[0])
            if len(args) >= 2 and parse_int(args[1]) is not None:
                values['decimal_places'] = parse_int(args[1])

        if attribute.documentation and not self._tag(attribute, 'help_text', 'description'):
            values['help_text'] = attribute.documentation.strip()
        self._values_from_tags(model.name, attribute, field_class, values)
        if self._tag(attribute, 'primary_key') is None and attribute.is_id:
            values['primary_key'] = True
        if name == 'id':
            values['primary_key'] = True

        # Required options.
        if field_class == 'CharField':
            values.setdefault('max_length', 255)
        if field_class == 'DecimalField':
            values.setdefault('max_digits', 10)
            values.setdefault('decimal_places', 2)
        if field_class in ('FileField', 'ImageField'):
            values.setdefault('upload_to', '%s/%s/' % (model.snake_name, name))

        # Multiplicity.
        if attribute.is_many and field_class != 'JSONField':
            comment = 'multi-valued %s attribute' % (attribute.attr_type or '')
            field_class = 'JSONField'
            for option in ('max_length', 'max_digits', 'decimal_places', 'choices', 'upload_to'):
                values.pop(option, None)
            choices = None
            values.setdefault('default', Default(Default.LIST))
            values.setdefault('blank', True)
        elif attribute.is_optional:
            if field_class in STRING_FIELDS or field_class in ('FileField', 'ImageField'):
                values.setdefault('blank', True)
            else:
                values.setdefault('null', True)
                values.setdefault('blank', True)

        # Primary keys.
        if values.get('primary_key') is True:
            if model.has_concrete_ancestor:
                self.warn('Primary key "%s.%s" ignored: the model inherits the key of its parent.', model.name,
                          attribute.name)
                return None
            if model.has_primary_key or any(f.is_primary_key for f in model.fields):
                self.warn('Model "%s" has more than one primary key; "%s" made unique instead.', model.name, name)
                del values['primary_key']
                values['unique'] = True
            else:
                for option in ('null', 'blank'):
                    values.pop(option, None)
                if field_class in INTEGER_FIELDS:
                    if name == 'id' and field_class in ('IntegerField', 'BigIntegerField'):
                        return None  # The automatic 'id' primary key is used.
                    field_class = AUTO_FIELDS.get(field_class, 'AutoField')
                elif field_class == 'UUIDField':
                    values.setdefault('default', Default(Default.UUID4))
                    values.setdefault('editable', False)

        # Default value.
        default = self._tag(attribute, 'default')
        if attribute.default_literal is not None and choices is not None:
            constant = choices.constant(attribute.default_literal)
            if constant:
                values['default'] = Default(Default.ENUM, choices=choices, constant=constant)
        else:
            text = default if default is not None else attribute.default
            if text is not None and 'default' not in values:
                converted = self._default(field_class, text, choices)
                if converted is None:
                    self.warn('Default value %r of "%s.%s" can\'t be used for a %s; ignored.', text, model.name,
                              attribute.name, field_class)
                else:
                    values['default'] = converted

        return self.new_field(name, field_class, values, comment=comment, origin=attribute)

    def _default(self, field_class, text, choices=None):
        """Default value converted for the field, or None when it can't be converted."""
        text = str(text).strip()
        if len(text) >= 2 and text[0] == text[-1] and text[0] in '"\'':
            text = text[1:-1]
        if choices is not None:
            constant = choices.constant(text)
            return Default(Default.ENUM, choices=choices, constant=constant) if constant else None
        if field_class == 'BooleanField':
            value = parse_bool(text)
            return None if value is None else Default(Default.VALUE, value)
        if field_class in INTEGER_FIELDS:
            value = parse_int(text)
            return None if value is None else Default(Default.VALUE, value)
        if field_class == 'FloatField':
            try:
                return Default(Default.VALUE, float(text))
            except ValueError:
                return None
        if field_class == 'DecimalField':
            try:
                decimal.Decimal(text)
            except decimal.InvalidOperation:
                return None
            return Default(Default.DECIMAL, text)
        if field_class in STRING_FIELDS:
            return Default(Default.VALUE, text)
        if field_class in DATE_FIELDS and text.lower().rstrip('()') in NOW_VALUES:
            return Default(Default.TODAY if field_class == 'DateField' else Default.NOW)
        return None

    # ----------------------------------------------------------- relationships
    def _relation_fields(self):
        """(owner entity, field) for every association of the project."""
        result = []
        for association in self.project.associations:
            source_model = self._by_class_id.get(association.source.class_id)
            target_model = self._by_class_id.get(association.target.class_id)
            if source_model is None or target_model is None:
                continue
            field = self._relation_field(association, source_model, target_model)
            if field is not None:
                result.append(field)
        return result

    def _relation_field(self, association, source_model, target_model):
        source, target = association.source, association.target
        composite = source.is_composite or target.is_composite

        if source.is_many and target.is_many:
            # Many-to-many: declared on the source (navigation origin).
            owner, other, owner_end, other_end = source_model, target_model, source, target
            field_class = 'ManyToManyField'
        elif source.is_many or target.is_many:
            # One-to-many: the foreign key goes on the 'many' side.
            if target.is_many:
                owner, other, owner_end, other_end = target_model, source_model, target, source
            else:
                owner, other, owner_end, other_end = source_model, target_model, source, target
            field_class = 'ForeignKey'
        else:
            # One-to-one: on the part of a composition, on the side whose counterpart is
            # mandatory, or on the source.
            if composite:
                part_is_target = target.is_composite
            else:
                part_is_target = source.lower >= 1 and target.lower == 0
            if part_is_target:
                owner, other, owner_end, other_end = target_model, source_model, target, source
            else:
                owner, other, owner_end, other_end = source_model, target_model, source, target
            field_class = 'OneToOneField'

        default_name = other.snake_name
        if field_class == 'ManyToManyField':
            default_name = pluralize(default_name)
        name = field_name(other_end.name or (association.name if association.implicit else '') or default_name)
        values = {}

        if field_class == 'ManyToManyField':
            if other_end.is_optional:
                values['blank'] = True
        else:
            nullable = other_end.is_optional
            if composite:
                on_delete = 'CASCADE'
            elif nullable:
                on_delete = 'SET_NULL'
            else:
                on_delete = 'PROTECT'
            values['on_delete'] = on_delete
            if nullable:
                values['null'] = True
                values['blank'] = True

        if owner_end.name and not (owner is other and field_class == 'ManyToManyField'):
            values['related_name'] = field_name(owner_end.name)

        documentation = other_end.documentation or association.documentation
        if documentation:
            values['help_text'] = documentation.strip()

        # Tagged values of the association and of the referenced end.
        for element in (association, other_end):
            self._values_from_tags(owner.name, _Named(element, name), field_class, values)
            on_delete = self._tag(element, 'on_delete')
            if on_delete:
                on_delete = on_delete.split('.')[-1].upper()
                if on_delete in ON_DELETE:
                    values['on_delete'] = on_delete
                else:
                    self.warn('Unknown on_delete "%s" in "%s.%s".', on_delete, owner.name, name)
        for option in ('max_length', 'max_digits', 'decimal_places', 'upload_to', 'primary_key'):
            values.pop(option, None)
        if field_class == 'ManyToManyField':
            values.pop('null', None)
            values.pop('on_delete', None)
        elif values.get('on_delete') == 'SET_NULL' and values.get('null') is not True:
            values['null'] = True

        field = self.new_field(name, field_class, values, is_relation=True, target=other, origin=association)
        return owner, field

    def _fix_abstract_related_names(self):
        """Related names in abstract models must be unique per concrete child."""
        for model in self.models:
            if not model.is_abstract:
                continue
            for field in model.fields:
                related = field.values.get('related_name')
                if field.is_relation and related and '%(class)s' not in related:
                    field.values['related_name'] = '%(class)s_' + related

    def _resolve_reverse_clashes(self):
        """Give explicit related names to relationships whose reverse accessors would clash."""
        for _ in range(3):
            seen = {}
            clashes = []
            for model in self.models:
                if model.is_abstract:
                    continue
                for field in model.table_fields:
                    if not field.is_relation:
                        continue
                    target = model if field.target is field.owner else field.target
                    if field.is_many_to_many and target is model:
                        continue  # symmetrical: no reverse accessor
                    related = field.values.get('related_name')
                    if related:
                        names = {related.replace('%(class)s', model.name.lower())}
                    else:
                        lower = model.name.lower()
                        names = {lower if field.field_class == 'OneToOneField' else lower + '_set', lower}
                    for name in names:
                        key = (id(target), name)
                        if name in target.field_names() or name in ('pk', 'objects'):
                            clashes.append((model, field))
                        elif key in seen and seen[key] != (model, field):
                            clashes.extend([seen[key], (model, field)])
                        seen[key] = (model, field)
            if not clashes:
                return
            for model, field in clashes:
                owner = field.owner or model
                related = '%s_%s' % (owner.snake_name, field.name)
                if field.field_class != 'OneToOneField':
                    related = pluralize(related) if not field.is_many_to_many else related + '_set'
                if owner.is_abstract:
                    related = '%(class)s_' + field.name + '_set'
                field.values['related_name'] = related
        self.warn('Could not resolve all reverse accessor clashes; check the related_name options.')

    # -------------------------------------------------------------- meta/str
    def _meta(self, model):
        classe = model.classe
        meta = []
        if model.is_abstract:
            meta.append(('abstract', True))
        table = self._tag(classe, 'db_table', 'tablename')
        if table and not model.is_abstract:
            meta.append(('db_table', self.safe_table_name(table, model)))
        ordering = self._tag(classe, 'ordering')
        if ordering:
            names = []
            valid = model.field_names() | {'pk', 'id'}
            for item in re.split(r'[,\s]+', ordering.strip('[]()')):
                item = item.strip('\'"')
                if not item:
                    continue
                descending = item.startswith('-')
                name = field_name(item.lstrip('-'))
                if name in valid:
                    names.append(('-' if descending else '') + name)
                else:
                    self.warn('Unknown field "%s" in the ordering of "%s"; ignored.', item, model.name)
            if names:
                meta.append(('ordering', names))
        verbose_name = self._tag(classe, 'verbose_name', 'title')
        if verbose_name:
            meta.append(('verbose_name', verbose_name))
        plural = self._tag(classe, 'verbose_name_plural')
        if plural:
            meta.append(('verbose_name_plural', plural))
        model.meta_values = meta

    def _str(self, model):
        inherited = [a for a in model.ancestors if a.str_field or a.str_is_fallback]
        if any(a.str_field for a in inherited):
            return  # inherits a representation based on a field
        candidates = [f for f in model.all_fields
                      if f.field_class in ('CharField', 'EmailField', 'SlugField') and not f.has_choices]
        preferred = [f for f in candidates if f.name in STR_FIELD_NAMES]
        chosen = (sorted(preferred, key=lambda f: STR_FIELD_NAMES.index(f.name)) or candidates)
        if chosen:
            model.str_field = chosen[0].name
        elif not inherited:
            model.str_is_fallback = True


class _Named(object):
    """Adapter giving an association (end) the interface used by ``_values_from_tags``."""

    def __init__(self, element, name):
        self.tagged_values = element.tagged_values
        self.name = name
