# -*- coding: utf-8 -*-
"""Spring Boot rendering of the API contract (:mod:`uml2fmw.mapping.api`): JPA entities, DTO records,
REST controllers, Spring Security configuration and Flyway migrations.

Mapping (see ``docs/mapping.md``):

* concrete entities -> ``@Entity`` classes; abstract entities -> ``@MappedSuperclass`` (Java has single
  inheritance: fields of other abstract ancestors are copied into the class);
* inheritance between concrete entities -> ``InheritanceType.JOINED`` with an ``entity_type`` discriminator;
* foreign keys -> ``@ManyToOne``/``@OneToOne`` with ``@JoinColumn(name = "<name>_id")``; many-to-many ->
  ``@ManyToMany`` with ``@JoinTable``; ``on_delete`` -> ``ON DELETE`` of the foreign keys, in the SQL;
* enumerations -> Java enums stored (and sent as JSON) by value;
* the database schema is created by Flyway from ``db/migration/{h2,postgresql}/V1__initial_schema.sql``,
  generated here with the types Hibernate expects, and Hibernate only validates it.

JSON field names are given explicitly (``@JsonProperty``), so they follow the contract whatever the Java names.
"""

import hashlib
import re

from ...mapping.api import ApiEntity, ApiField, ApiSchema
from ...mapping.schema import Choices, Default

JAVA_KEYWORDS = frozenset('''
abstract assert boolean break byte case catch char class const continue default do double else enum extends false
final finally float for goto if implements import instanceof int interface long native new null package private
protected public return short static strictfp super switch synchronized this throw throws transient true try void
volatile while var record yield sealed permits
'''.split())
#: Types of java.lang and types referenced by the generated code: classes of the model can't use these names.
JAVA_RESERVED_TYPES = frozenset('''
Object String Integer Long Short Byte Boolean Double Float Character Number Math System Record Enum Class Thread
Error Exception Override Void Iterable Runtime Module Package Process Comparable Deprecated Runnable Throwable
StringBuilder SafeVarargs FunctionalInterface Objects List ArrayList Map LinkedHashMap Set UUID BigDecimal LocalDate
LocalDateTime LocalTime Duration ZoneOffset JsonNode JsonProperty JsonFormat JsonValue JsonCreator Entity Table Column
Id GeneratedValue GenerationType ManyToOne OneToOne ManyToMany JoinColumn JoinTable FetchType Inheritance
InheritanceType DiscriminatorColumn DiscriminatorValue PrimaryKeyJoinColumn MappedSuperclass Convert Converter
AttributeConverter PrePersist PreUpdate JdbcTypeCode SqlTypes NotNull Size Digits PositiveOrZero Identified ObjectRef
Paginated Crud Permissions Application RestController RequestMapping GetMapping PostMapping PatchMapping DeleteMapping
PathVariable RequestParam RequestBody ResponseStatus HttpStatus Transactional Sort JpaRepository Repository
'''.split())
#: Field type -> Java type.
JAVA_TYPES = {
    'CharField': 'String', 'TextField': 'String', 'SlugField': 'String', 'EmailField': 'String', 'URLField': 'String',
    'GenericIPAddressField': 'String', 'FileField': 'String', 'ImageField': 'String', 'FilePathField': 'String',
    'IntegerField': 'Integer', 'AutoField': 'Integer', 'PositiveIntegerField': 'Integer',
    'SmallIntegerField': 'Short', 'SmallAutoField': 'Short', 'PositiveSmallIntegerField': 'Short',
    'BigIntegerField': 'Long', 'BigAutoField': 'Long', 'PositiveBigIntegerField': 'Long',
    'BooleanField': 'Boolean', 'FloatField': 'Double', 'DecimalField': 'BigDecimal', 'DateField': 'LocalDate',
    'DateTimeField': 'LocalDateTime', 'TimeField': 'LocalTime', 'DurationField': 'Duration', 'UUIDField': 'UUID',
    'JSONField': 'String', 'BinaryField': 'byte[]',
}
#: Java type -> SQL type (H2, PostgreSQL), as expected by Hibernate 7.
SQL_TYPES = {
    'Integer': ('integer', 'integer'), 'Short': ('smallint', 'smallint'), 'Long': ('bigint', 'bigint'),
    'Boolean': ('boolean', 'boolean'), 'Double': ('float(53)', 'float(53)'), 'LocalDate': ('date', 'date'),
    'LocalDateTime': ('timestamp(6)', 'timestamp(6)'), 'LocalTime': ('time(0)', 'time(0)'),
    'Duration': ('numeric(21,0)', 'numeric(21,0)'), 'UUID': ('uuid', 'uuid'),
    'byte[]': ('varbinary(1048576)', 'bytea'),
}
DIALECTS = ('h2', 'postgresql')
LONG_TEXT = ('clob', 'text')


def camel_case(name):
    parts = [p for p in name.split('_') if p]
    if not parts:
        return name
    result = parts[0] + ''.join(p[:1].upper() + p[1:] for p in parts[1:])
    return result if result[0].isalpha() else 'f' + result


def java_string(text):
    """Java string literal."""
    escaped = str(text).replace('\\', '\\\\').replace('"', '\\"').replace('\n', '\\n').replace('\r', '\\r')
    return '"%s"' % escaped


def java_doc(text, indent=''):
    text = (text or '').strip().replace('*/', '* /')
    if not text:
        return ''
    lines = text.splitlines()
    if len(lines) == 1:
        return '%s/** %s */' % (indent, lines[0])
    return '%s/**\n%s\n%s */' % (indent, '\n'.join('%s * %s' % (indent, line) if line.strip() else indent + ' *'
                                                   for line in lines), indent)


def java_type_of(type_ref):
    """Java type of a parameter or return value of a method (collections are ``List`` of the boxed type)."""
    if type_ref.kind == 'field':
        name = JAVA_TYPES.get(type_ref.field_class, 'Object')
    elif type_ref.kind == 'model':
        name = type_ref.entity.java_name
    elif type_ref.kind == 'choices':
        name = type_ref.choices.java_name
    else:
        name = 'Object'
    return 'List<%s>' % name if type_ref.many else name


def quote(name):
    return '"%s"' % name


def constraint_name(prefix, table, column=''):
    name = '%s_%s%s' % (prefix, table, '_' + column if column else '')
    if len(name) > 63:  # PostgreSQL limit
        name = name[:54] + '_' + hashlib.sha1(name.encode('utf-8')).hexdigest()[:8]
    return name


class JavaChoices(Choices):
    """Java enum generated from a UML enumeration (stored and sent as JSON by value)."""

    @property
    def java_name(self):
        return self.name + 'Choice' if self.name in JAVA_RESERVED_TYPES or self.name in JAVA_KEYWORDS else self.name

    @property
    def constants(self):
        return ['%s(%s)' % (constant, java_string(value)) for constant, value, _ in self.members]

    @property
    def documentation(self):
        return self.enumeration.documentation

    @property
    def javadoc(self):
        return java_doc(self.enumeration.documentation)


class SpringField(ApiField):
    """A field rendered as JPA attribute and DTO record component."""

    @property
    def java_name(self):
        name = camel_case(self.name)
        return name + 'Value' if name in JAVA_KEYWORDS else name

    @property
    def java_write_name(self):
        name = camel_case(self.write_name)
        return name + 'Value' if name in JAVA_KEYWORDS else name

    @property
    def capitalized(self):
        return self.java_name[:1].upper() + self.java_name[1:]

    @property
    def java_type(self):
        if self.is_many_to_many:
            return 'List<%s>' % self.target.java_name
        if self.is_relation:
            return self.target.java_name
        if self.has_choices:
            return self.choices.java_name
        return JAVA_TYPES[self.field_class]

    @property
    def json_value_type(self):
        """Type in the DTO records (JSON values)."""
        if self.is_many_to_many:
            return 'List<%s>' % self.target.pk_java_type
        if self.is_foreign_key:
            return self.target.pk_java_type
        if self.field_class == 'JSONField':
            return 'JsonNode'
        return self.java_type

    # ------------------------------------------------------------------- SQL
    def sql_type(self, dialect):
        index = DIALECTS.index(dialect)
        if self.has_choices or (self.is_text and self.max_length is not None):
            return 'varchar(%d)' % self.max_length
        if self.field_class in ('TextField', 'JSONField'):
            return LONG_TEXT[index]
        if self.field_class == 'DecimalField':
            return 'numeric(%d,%d)' % (self.max_digits, self.decimal_places)
        return SQL_TYPES[self.java_type][index]

    # ----------------------------------------------------------------- JPA
    def _default_expression(self):
        default = self.default
        if default is None:
            return '""' if self.has_empty_text_default else None
        if default.kind == Default.ENUM:
            return '%s.%s' % (self.choices.java_name, default.constant)
        if default.kind == Default.DECIMAL:
            return 'new BigDecimal(%s)' % java_string(default.value)
        if default.kind == Default.NOW:
            return 'LocalDateTime.now(ZoneOffset.UTC).truncatedTo(ChronoUnit.MICROS)'
        if default.kind == Default.TODAY:
            return 'LocalDate.now(ZoneOffset.UTC)'
        if default.kind == Default.LIST:
            return '"[]"'
        if default.kind == Default.UUID4:
            return None  # generated by Hibernate (primary key)
        value = default.value
        if isinstance(value, bool):
            return 'true' if value else 'false'
        if self.java_type == 'Long':
            return '%dL' % value
        if self.java_type == 'Short':
            return '(short) %d' % value
        if self.java_type == 'Double':
            return repr(float(value))
        if self.java_type == 'String':
            return java_string(value)
        return str(value)

    def jpa_lines(self, entity):
        """Annotations and declaration of the attribute in the entity class."""
        lines = []
        if self.is_many_to_many:
            table, owner_column, target_column = entity.association_table(self)
            lines.append('@ManyToMany')
            lines.append('@JoinTable(name = %s, joinColumns = @JoinColumn(name = %s), inverseJoinColumns = '
                         '@JoinColumn(name = %s))' % (java_string(table), java_string(owner_column),
                                                      java_string(target_column)))
            lines.append('private List<%s> %s = new ArrayList<>();' % (self.target.java_name, self.java_name))
            return lines
        if self.is_foreign_key:
            kind = 'OneToOne' if self.field_class == 'OneToOneField' else 'ManyToOne'
            lines.append('@%s(fetch = FetchType.LAZY)' % kind)
            lines.append('@JoinColumn(name = %s)' % java_string(self.column_name))
            lines.append('private %s %s;' % (self.target.java_name, self.java_name))
            return lines
        if self.is_primary_key:
            lines.append('@Id')
            if self.is_auto:
                lines.append('@GeneratedValue(strategy = GenerationType.IDENTITY)')
            elif self.field_class == 'UUIDField' and self.default is not None:
                lines.append('@GeneratedValue(strategy = GenerationType.UUID)')
        column = ['name = %s' % java_string(self.values.get('db_column') or self.name)]
        if not self.is_nullable and not self.is_primary_key:
            column.append('nullable = false')
        if self.max_length is not None and (self.is_text or self.has_choices):
            column.append('length = %d' % self.max_length)
        if self.field_class == 'DecimalField':
            column.append('precision = %d, scale = %d' % (self.max_digits, self.decimal_places))
        if self.field_class == 'BinaryField':
            column.append('length = 1048576')
        if self.has_choices:
            lines.append('@Convert(converter = %s.Converter.class)' % self.choices.java_name)
        if self.field_class in ('TextField', 'JSONField'):
            lines.append('@JdbcTypeCode(SqlTypes.LONG32VARCHAR)')
        lines.append('@Column(%s)' % ', '.join(column))
        default = self._default_expression()
        lines.append('private %s %s%s;' % (self.java_type, self.java_name, ' = %s' % default if default else ''))
        return lines

    @property
    def auto_timestamp(self):
        """Expression of the automatic value of auto_now/auto_now_add fields, or None."""
        if self.values.get('auto_now') or self.values.get('auto_now_add'):
            return 'LocalDate.now(ZoneOffset.UTC)' if self.field_class == 'DateField' else \
                'LocalDateTime.now(ZoneOffset.UTC).truncatedTo(ChronoUnit.MICROS)'  # database precision
        return None

    # ----------------------------------------------------------------- DTOs
    def _constraints(self, create):
        annotations = []
        if create and self.is_required_on_create:
            annotations.append('@NotNull(message = "Field required")')
        if self.is_many_to_many and create and not self.is_blank:
            annotations.append('@Size(min = 1, message = "Select at least one.")')
        if self.is_relation or self.has_choices:
            return annotations
        if self.max_length is not None and self.is_text:
            annotations.append('@Size(max = %d, message = "At most %d characters.")'
                               % (self.max_length, self.max_length))
        if self.field_class == 'DecimalField':
            whole = self.max_digits - self.decimal_places
            annotations.append('@Digits(integer = %d, fraction = %d, message = "At most %d digits before the '
                               'decimal point and %d after it.")' % (whole, self.decimal_places, whole,
                                                                     self.decimal_places))
        if self.is_positive:
            annotations.append('@PositiveOrZero(message = "Must be 0 or more.")')
        return annotations

    def write_component(self, create):
        annotations = ['@JsonProperty(%s)' % java_string(self.write_name)] + self._constraints(create)
        return '%s %s %s' % (' '.join(annotations), self.json_value_type, self.java_write_name)

    def read_components(self):
        if self.is_many_to_many:
            return ['@JsonProperty(%s) List<ObjectRef> %s' % (java_string(self.name), self.java_name)]
        if self.is_foreign_key:
            return ['@JsonProperty(%s) %s %sId' % (java_string(self.column_name), self.target.pk_java_type,
                                                   self.java_name),
                    '@JsonProperty(%s) ObjectRef %s' % (java_string(self.name), self.java_name)]
        decimal = '@JsonFormat(shape = JsonFormat.Shape.STRING) ' if self.field_class == 'DecimalField' else ''
        return ['@JsonProperty(%s) %s%s %s' % (java_string(self.name), decimal, self.json_value_type, self.java_name)]

    def read_arguments(self, variable='entity'):
        getter = '%s.get%s()' % (variable, self.capitalized)
        if self.is_many_to_many:
            return ['ObjectRef.list(%s)' % getter]
        if self.is_foreign_key:
            return ['%s == null ? null : %s.get%s()' % (getter, getter, self.target.pk_capitalized),
                    'ObjectRef.of(%s)' % getter]
        if self.field_class == 'JSONField':
            return ['crud.readJson(%s)' % getter]
        return [getter]

    def apply_lines(self, entity, updating):
        """Statements setting the attribute from the DTO ``data`` (and recording the changes)."""
        value = 'data.%s()' % self.java_write_name
        name = java_string(self.write_name)
        setter = 'entity.set%s' % self.capitalized
        getter = 'entity.get%s()' % self.capitalized
        if self.is_many_to_many:
            expression = 'crud.references(%s, %s, %s)' % (self.target.repository_field, value, name)
            old = 'ObjectRef.keys(%s)' % getter
        elif self.is_foreign_key:
            expression = 'crud.reference(%s, %s, %s)' % (self.target.repository_field, value, name)
            old = '%s == null ? null : %s.get%s()' % (getter, getter, self.target.pk_capitalized)
        elif self.field_class == 'JSONField':
            expression = 'crud.writeJson(%s)' % value
            old = 'crud.readJson(%s)' % getter
        else:
            expression, old = value, getter
        new = value if not self.is_many_to_many else value
        condition = 'body.has(%s)' % name if updating else '%s != null' % value
        return ['if (%s) {' % condition,
                '    changes.change(%s, %s, %s);' % (name, old, new),
                '    %s(%s);' % (setter, expression),
                '}']


class SpringEntity(ApiEntity):
    """An entity rendered as JPA entity, repository, DTOs and controller."""

    @property
    def java_name(self):
        return self.name + 'Model' if self.name in JAVA_RESERVED_TYPES or self.name in JAVA_KEYWORDS else self.name

    @property
    def variable(self):
        return self.java_name[:1].lower() + self.java_name[1:]

    @property
    def repository_field(self):
        return self.variable + 'Repository'

    @property
    def javadoc(self):
        return java_doc(self.classe.documentation)

    @property
    def java_parent(self):
        """Superclass: the concrete parent (joined inheritance) or an abstract parent (mapped superclass)."""
        return self.concrete_parent or next(iter(self.parents), None)

    @property
    def java_chain(self):
        """Entities whose fields are inherited through Java's superclass chain."""
        chain, parent = [], self.java_parent
        while parent is not None:
            chain.append(parent)
            parent = parent.java_parent
        return chain

    @property
    def declared_fields(self):
        """Fields declared in this class: own fields and those of abstract ancestors outside the Java chain."""
        chain = self.java_chain
        copied = []
        for ancestor in reversed(self.ancestors):
            if ancestor.is_abstract and ancestor not in chain and all(ancestor not in a.ancestors for a in chain):
                copied.extend(f for f in ancestor.fields if f not in copied)
        if len([p for p in self.parents if not p.is_abstract]) > 1:
            self.schema.warn('"%s" has several concrete parents; only "%s" is used by JPA.', self.name,
                             self.concrete_parent.name)
        return copied + list(self.fields)

    @property
    def pk_java_type(self):
        return self.pk_field.java_type if self.pk_field is not None else 'Long'

    @property
    def pk_java_name(self):
        return self.pk_field.java_name if self.pk_field is not None else 'id'

    @property
    def pk_capitalized(self):
        return self.pk_java_name[:1].upper() + self.pk_java_name[1:]

    @property
    def defines_pk(self):
        """Whether the automatic 'id' is declared in this class (roots without an explicit key)."""
        return not self.is_abstract and self.concrete_parent is None and self.pk_field is None

    @property
    def class_annotations(self):
        if self.is_abstract:
            return ['@MappedSuperclass']
        lines = ['@Entity', '@Table(name = %s)' % java_string(self.table_name)]
        if self.is_polymorphic:
            if self.concrete_parent is None:
                lines.append('@Inheritance(strategy = InheritanceType.JOINED)')
                lines.append('@DiscriminatorColumn(name = %s, length = 50)' % java_string(self.discriminator))
            else:
                lines.append('@PrimaryKeyJoinColumn(name = %s)' % java_string(self.pk_name))
            lines.append('@DiscriminatorValue(%s)' % java_string(self.snake_name))
        return lines

    @property
    def class_declaration(self):
        abstract = 'abstract ' if self.is_abstract else ''
        parent = self.java_parent
        extends = ' extends %s' % parent.java_name if parent is not None else ''
        implements = ' implements Identified' if parent is None else ''
        return 'public %sclass %s%s%s {' % (abstract, self.java_name, extends, implements)

    @property
    def attribute_blocks(self):
        blocks = []
        if self.defines_pk:
            blocks.append(['@Id', '@GeneratedValue(strategy = GenerationType.IDENTITY)', '@Column(name = "id")',
                           'private Long id;'])
        for field in self.declared_fields:
            if field.in_api or field.field_class == 'BinaryField':
                blocks.append(field.jpa_lines(self))
        return blocks

    @property
    def method_sources(self):
        """Source of the not-implemented methods of the operations of the class (see mapping/operations.py)."""
        sources = []
        for method in self.methods:
            arguments = ', '.join('%s %s' % (java_type_of(a.type), a.java_name) for a in method.arguments)
            returns = java_type_of(method.returns) if method.returns is not None else 'void'
            message = java_string('%s.%s is not implemented yet' % (self.name, method.java_name))
            lines = []
            if method.documentation:
                lines.append(java_doc(method.documentation, '    '))
            lines += ['    public %s%s %s(%s) {' % ('static ' if method.is_static else '', returns,
                                                    method.java_name, arguments),
                      '        throw new UnsupportedOperationException(%s);' % message,
                      '    }']
            sources.append('\n'.join(lines))
        return sources

    @property
    def accessors(self):
        """(type, capitalized name, attribute) of the getters/setters."""
        result = []
        if self.defines_pk:
            result.append(('Long', 'Id', 'id'))
        for field in self.declared_fields:
            result.append((field.java_type, field.capitalized, field.java_name))
        return result

    @property
    def timestamp_fields(self):
        """Fields set automatically when the object is created (auto_now and auto_now_add)."""
        return [f for f in self.declared_fields if f.auto_timestamp]

    @property
    def update_timestamp_fields(self):
        """Fields set automatically on every update (auto_now)."""
        return [f for f in self.timestamp_fields if f.values.get('auto_now')]

    @property
    def declares_pk_accessor(self):
        """Whether this class implements Identified.primaryKey() (the top of the Java hierarchy does)."""
        return self.java_parent is None

    @property
    def representation(self):
        """Java expression of toString()."""
        field = self.representation_field
        if field:
            owner = next(f for f in self.all_fields if f.name == field)
            return 'String.valueOf(get%s())' % owner.capitalized
        return 'getClass().getSimpleName() + " #" + primaryKey()'

    @property
    def create_components(self):
        return [field.write_component(True) for field in self.create_fields]

    @property
    def update_components(self):
        return [field.write_component(False) for field in self.update_fields]

    @property
    def read_components(self):
        components = ['@JsonProperty("id") Long id'] if self.pk_field is None else []
        for field in self.api_fields:
            components.extend(field.read_components())
        return components

    @property
    def read_arguments(self):
        arguments = ['entity.getId()'] if self.pk_field is None else []
        for field in self.api_fields:
            arguments.extend(field.read_arguments())
        return arguments

    @property
    def sort_source(self):
        orders = ['Sort.Order.%s(%s)' % ('desc' if descending else 'asc', java_string(field.java_name))
                  for field, descending in self.ordering_fields]
        return 'Sort.by(%s)' % ', '.join(orders or ['Sort.Order.asc(%s)' % java_string(self.pk_java_name)])

    @property
    def referenced_entities(self):
        """Entities whose repositories the controller needs (targets of relationships)."""
        result = []
        for field in self.create_fields:
            if field.is_relation and field.target not in result and field.target is not self:
                result.append(field.target)
        return result

    @property
    def imports(self):
        """Imports of the entity class."""
        text = '\n'.join(line for block in self.attribute_blocks for line in block)
        text += ' '.join(t for t, _, _ in self.accessors) + ' '.join(f.auto_timestamp for f in self.timestamp_fields)
        text += ' '.join(self.method_sources)
        names = []
        for name, module in (('BigDecimal', 'java.math.BigDecimal'), ('Duration', 'java.time.Duration'),
                             ('LocalDate', 'java.time.LocalDate'), ('LocalDateTime', 'java.time.LocalDateTime'),
                             ('LocalTime', 'java.time.LocalTime'), ('ZoneOffset', 'java.time.ZoneOffset'),
                             ('ChronoUnit', 'java.time.temporal.ChronoUnit'),
                             ('ArrayList', 'java.util.ArrayList'), ('List', 'java.util.List'),
                             ('UUID', 'java.util.UUID')):
            if re.search(r'\b%s\b' % name, text):
                names.append(module)
        if '@JdbcTypeCode' in text:
            names += ['org.hibernate.annotations.JdbcTypeCode', 'org.hibernate.type.SqlTypes']
        return names

    # ------------------------------------------------------------------ SQL
    def sql_statements(self, dialect):
        """(CREATE TABLE statements, ALTER TABLE statements) of the entity's tables."""
        table = self.table_name
        columns, constraints, alters, creates = [], [], [], []
        pk_columns = []
        if self.concrete_parent is not None:
            parent = self.concrete_parent
            root_key = self.root.pk_field
            key_type = root_key.sql_type(dialect) if root_key is not None else 'bigint'
            columns.append('%s %s not null' % (quote(self.pk_name), key_type))
            pk_columns.append(self.pk_name)
            alters.append('alter table %s add constraint %s foreign key (%s) references %s (%s) on delete cascade'
                          % (quote(table), quote(constraint_name('fk', table, self.pk_name)), quote(self.pk_name),
                             quote(parent.table_name), quote(parent.pk_name)))
        elif self.pk_field is None:
            columns.append('"id" bigint generated by default as identity')
            pk_columns.append('id')
        if self.is_polymorphic and self.concrete_parent is None:
            columns.append('%s varchar(50) not null' % quote(self.discriminator))
        for field in self.table_fields:
            if not (field.in_api or field.field_class == 'BinaryField'):
                continue
            if field.is_many_to_many:
                creates.append(self._join_table(field, dialect, alters))
                continue
            if field.is_foreign_key:
                target = field.target
                key_type = target.root.pk_field.sql_type(dialect) if target.root.pk_field is not None else 'bigint'
                null = '' if field.is_nullable else ' not null'
                columns.append('%s %s%s' % (quote(field.column_name), key_type, null))
                rule = field.on_delete_sql
                alters.append('alter table %s add constraint %s foreign key (%s) references %s (%s)%s'
                              % (quote(table), quote(constraint_name('fk', table, field.column_name)),
                                 quote(field.column_name), quote(target.table_name), quote(target.pk_name),
                                 ' on delete %s' % rule.lower() if rule else ''))
                if field.field_class == 'OneToOneField':
                    constraints.append('constraint %s unique (%s)' % (
                        quote(constraint_name('uq', table, field.column_name)), quote(field.column_name)))
                continue
            column = field.values.get('db_column') or field.name
            definition = '%s %s' % (quote(column), field.sql_type(dialect))
            if field.is_primary_key:
                if field.is_auto:
                    definition += ' generated by default as identity'
                pk_columns.append(column)
            elif not field.is_nullable:
                definition += ' not null'
            columns.append(definition)
            if field.values.get('unique') and not field.is_primary_key:
                constraints.append('constraint %s unique (%s)'
                                   % (quote(constraint_name('uq', table, column)), quote(column)))
            if field.values.get('db_index') and not field.values.get('unique'):
                creates.append('create index %s on %s (%s)'
                               % (quote(constraint_name('ix', table, column)), quote(table), quote(column)))
        primary_key = 'constraint %s primary key (%s)' % (quote(constraint_name('pk', table)),
                                                          ', '.join(quote(c) for c in pk_columns))
        constraints.insert(0, primary_key)
        body = ',\n'.join('    ' + item for item in columns + constraints)
        return ['create table %s (\n%s\n)' % (quote(table), body)] + creates, alters

    def _join_table(self, field, dialect, alters):
        table, owner_column, target_column = self.association_table(field)
        target = self if field.is_self_reference else field.target
        owner_type = self.root.pk_field.sql_type(dialect) if self.root.pk_field is not None else 'bigint'
        target_type = target.root.pk_field.sql_type(dialect) if target.root.pk_field is not None else 'bigint'
        for column, references in ((owner_column, self), (target_column, target)):
            alters.append('alter table %s add constraint %s foreign key (%s) references %s (%s) on delete cascade'
                          % (quote(table), quote(constraint_name('fk', table, column)), quote(column),
                             quote(references.table_name), quote(references.pk_name)))
        return ('create table %s (\n    %s %s not null,\n    %s %s not null,\n    constraint %s primary key (%s, %s)\n)'
                % (quote(table), quote(owner_column), owner_type, quote(target_column), target_type,
                   quote(constraint_name('pk', table)), quote(owner_column), quote(target_column)))


#: Tables of the users, roles, sign-in attempts and audit log (H2, PostgreSQL).
SECURITY_SQL = '''create table "auth_user" (
    "id" bigint generated by default as identity,
    "username" varchar(150) not null,
    "full_name" varchar(150) not null,
    "email" varchar(254) not null,
    "password_hash" varchar(255) not null,
    "is_active" boolean not null,
    "created_at" timestamp(6) not null,
    "last_login" timestamp(6),
    "password_changed_at" timestamp(6),
    constraint "pk_auth_user" primary key ("id"),
    constraint "uq_auth_user_username" unique ("username")
);
create table "auth_user_role" (
    "user_id" bigint not null,
    "role" varchar(50) not null,
    constraint "pk_auth_user_role" primary key ("user_id", "role"),
    constraint "fk_auth_user_role_user_id" foreign key ("user_id") references "auth_user" ("id") on delete cascade
);
create table "auth_login_attempt" (
    "id" bigint generated by default as identity,
    "username" varchar(150) not null,
    "ip_address" varchar(45) not null,
    "success" boolean not null,
    "at" timestamp(6) not null,
    constraint "pk_auth_login_attempt" primary key ("id")
);
create index "ix_auth_login_attempt_username" on "auth_login_attempt" ("username", "at");
create index "ix_auth_login_attempt_ip_address" on "auth_login_attempt" ("ip_address", "at");
create table "audit_log" (
    "id" bigint generated by default as identity,
    "at" timestamp(6) not null,
    "user_id" bigint,
    "username" varchar(150) not null,
    "action" varchar(30) not null,
    "entity" varchar(100) not null,
    "object_pk" varchar(100) not null,
    "object_label" varchar(255) not null,
    "changes" %(text)s,
    "ip_address" varchar(45) not null,
    constraint "pk_audit_log" primary key ("id")
);
create index "ix_audit_log_at" on "audit_log" ("at");
create index "ix_audit_log_entity" on "audit_log" ("entity");
'''


class SpringApp(ApiSchema):
    """Everything the Spring Boot scaffold needs to know about the project."""

    entity_class = SpringEntity
    field_class = SpringField
    choices_class = JavaChoices

    def __init__(self, project, java_package=None):
        super(SpringApp, self).__init__(project)
        if java_package is not None:
            segments = java_package.split('.')
            if not all(re.match(r'^[a-z_][a-z0-9_]*$', s) and s not in JAVA_KEYWORDS for s in segments):
                raise ValueError('Invalid Java package "%s": use lowercase names separated by dots, e.g. '
                                 'com.acme.shop.' % java_package)
        self.java_package = java_package or self.default_java_package(project.package)

    @staticmethod
    def default_java_package(package):
        segment = package + '_' if package in JAVA_KEYWORDS else package
        return 'com.example.%s' % segment

    @property
    def java_path(self):
        return self.java_package.replace('.', '/')

    @property
    def artifact_id(self):
        return self.label.replace('_', '-')

    @property
    def application_class(self):
        return 'Application'

    @property
    def file_expansions(self):
        return {
            '+Entity+': [(m.java_name, {'model': m}) for m in self.models],
            '+Model+': [(m.java_name, {'model': m}) for m in self.api_models],
            '+Enum+': [(c.java_name, {'choices': c}) for c in self.choices],
        }

    def migration(self, dialect):
        """Flyway script creating the schema for ``dialect`` ('h2' or 'postgresql')."""
        creates, alters = [], []
        for entity in self.concrete_models:
            entity_creates, entity_alters = entity.sql_statements(dialect)
            creates.extend(entity_creates)
            alters.extend(entity_alters)
        header = ('-- Schema of %s (%s), generated by uml2fmw from the UML model.\n'
                  '-- Add new migrations (V2__...sql) instead of changing this file once it has been applied.\n\n'
                  % (self.project.name, dialect))
        statements = ';\n\n'.join(creates + alters) + ';\n' if creates else ''
        return header + statements + '\n-- Users, roles, sign-in attempts and audit log.\n' + \
            SECURITY_SQL % {'text': LONG_TEXT[DIALECTS.index(dialect)]}

    @property
    def h2_migration(self):
        return self.migration('h2')

    @property
    def postgresql_migration(self):
        return self.migration('postgresql')

    # -------------------------------------------------------------- security
    @property
    def roles_source(self):
        return ',\n'.join('        new Role(%s, %s, %s)'
                          % (java_string(name), java_string(label), java_string(description))
                          for name, label, description in self.role_data)

    @property
    def permissions_source(self):
        lines = []
        for resource, actions in sorted(self.permission_data.items()):
            entries = ', '.join('%s, Set.of(%s)' % (java_string(action), ', '.join(java_string(r) for r in roles))
                                for action, roles in sorted(actions.items()))
            lines.append('        Map.entry(%s, Map.of(%s))' % (java_string(resource), entries))
        return ',\n'.join(lines)

    # ------------------------------------------------------------------ tests
    @property
    def test_spec_source(self):
        """Java source of the description of the endpoints used by the generated tests."""
        entries = []
        for endpoint, spec in sorted(self.test_spec_data.items()):
            fields = ',\n'.join('                new FieldSpec(%s, %s, %s, %s)' % (
                java_string(name), java_string(kind), 'true' if required else 'false', self._java_map(options))
                for name, kind, required, options in spec['fields'])
            refs = ',\n'.join('                new RefSpec(%s, %s, %s, %s)' % (
                java_string(name), java_string(target), 'true' if required else 'false', 'true' if many else 'false')
                for name, target, required, many in spec['refs'])
            update = spec['update']
            update_source = 'null' if update is None else 'new FieldSpec(%s, %s, false, %s)' % (
                java_string(update[0]), java_string(update[1]), self._java_map(update[2]))
            entries.append('        Map.entry(%s, new ModelSpec(%s, %s,\n            List.of(\n%s),\n            '
                           'List.of(\n%s),\n            %s))' % (
                               java_string(endpoint), java_string(spec['pk']), java_string(spec['pk_type']),
                               fields, refs, update_source))
        return ',\n'.join(entries)

    @staticmethod
    def _java_map(options):
        items = []
        for key, value in sorted(options.items()):
            if isinstance(value, list):
                value = 'List.of(%s)' % ', '.join(java_string(v) for v in value)
            else:
                value = str(value)
            items.append('%s, %s' % (java_string(key), value))
        return 'Map.of(%s)' % ', '.join(items)


def template_context(project, java_package=None):
    """Variables available to the templates of the spring scaffold."""
    app = SpringApp(project, java_package)
    return {'app': app, 'file_expansions': app.file_expansions, 'path_replacements': {'+javapath+': app.java_path}}
