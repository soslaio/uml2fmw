# UML mapping

How uml2fmw translates a UML class model into code. The decisions (field types, keys, relationships, names) are
taken once, in `uml2fmw/mapping/schema.py`, and shared by the Django, FastAPI and Spring Boot generators; the
sections [FastAPI](#fastapi-sqlalchemy--pydantic), [Spring Boot](#spring-boot-jpa--flyway) and [React](#react)
describe how that schema is rendered there.

The tables use Django's field names (`CharField`, `ForeignKey`...) as the common vocabulary.

Everything the generator can't map cleanly is reported as a warning, both on the console and (Django) at the end of
the generated `README.md`.

## Project

| UML | Django |
| --- | --- |
| Model name (`<uml:Model name>` / VP project name) | Name of the generated folder and Django app (snake_case, e.g. `Library` -> `library`) |
| Model comment | - |
| Tagged value `author` on the model | - (read, but no generated code uses it) |
| Tagged value `roles` on the model | Roles of the application (default: `admin, editor, viewer`), see [security.md](security.md) |
| Tagged values `view_roles`, `create_roles`, `update_roles`, `delete_roles` on the model | Default permissions of every class |

Model tagged values are the tags of a stereotype applied to the model, or those of the single package holding the
model (as exported by Enterprise Architect).

## Classes

| UML | Django |
| --- | --- |
| Class | `models.Model` subclass. Names that aren't ASCII identifiers are converted to PascalCase (`Endereço de entrega` -> `EnderecoDeEntrega`); names that would shadow Python builtins or the generated imports are capitalized (`models` -> `Models`); case-insensitive duplicates are numbered (Django requires unique names). Renames are reported as warnings |
| Abstract class (`isAbstract`) | `class Meta: abstract = True`, unless a relationship points to it or it specializes a concrete class (Django can't reference abstract models); a warning is issued in that case |
| Generalization | Model inheritance (multi-table inheritance for concrete parents). Parents are always declared first |
| Class comment | Model docstring |
| Stereotype `view_class` | Only these classes get pages (Django views/forms/URLs, React menu entries). If no class has it, every concrete model gets pages. The Django admin and the API always include every concrete model |

Class tagged values:

| Tagged value | Meta option |
| --- | --- |
| `db_table` or `tablename` | `db_table` |
| `verbose_name` or `title` | `verbose_name` |
| `verbose_name_plural` | `verbose_name_plural` |
| `ordering` (e.g. `-createdAt, title`) | `ordering = ['-created_at', 'title']` (unknown fields are dropped) |
| `view_roles`, `create_roles`, `update_roles`, `delete_roles` | Roles allowed to do each action (all frameworks; see [security.md](security.md)) |

A subclass takes the **ordering** of its nearest ancestor that has one (abstract or concrete) when it has none of its
own, in every framework (the Django `Meta` of each model writes it explicitly, so a class with a `verbose_name` of
its own does not lose it). **Names** (`verbose_name`, `verbose_name_plural`, `title`) are never inherited: a subclass
is called by its own name even when its abstract parent has a `verbose_name`.

Names used by the generated applications themselves are avoided: classes named `UserAccount`, `UserRole`,
`UserSession`, `LoginAttempt`, `AuditLogEntry`, `ObjectRef` or `Paginated` are renamed (with a warning), tables
named like the tables of users, sessions, the audit log or the migration tools (`auth_user`, `auth_session`,
`audit_log`, `django_session`, `alembic_version`, `flyway_schema_history`...) get a `_data` suffix, and API paths
that would clash with `/api/auth`, `/api/users`, `/api/roles`, `/api/audit`, `/api/health` or `/docs` get an `app-`
prefix (a `User` class is served at `/api/app-users`).

`__str__` returns the first text field named `name`, `title`, `full_name`, `nome`, `titulo`, `label`, `description`,
`descricao`, `code`, `codigo`, `username` or `email`, otherwise the first text field, otherwise `"<Class> #<pk>"`.

## Attributes

Attribute names are converted to snake_case (`firstName` -> `first_name`). Python keywords and names used by Django
or SQLAlchemy models (`pk`, `objects`, `check`, `save`, `delete`, `clean`, `metadata`, `registry`...) get a `_field`
suffix. Static and derived attributes
are skipped; attributes redefining an inherited field are skipped with a warning. An attribute named after the database
column of a relationship of the same class (e.g. `customer_id` next to a `customer` association) is skipped, as Django
creates that column itself.

### Types

Type names are case-insensitive; arguments in parentheses are used (`String(50)` -> `max_length=50`,
`Numeric(10, 2)` -> `max_digits=10, decimal_places=2`). Primitive types from UML, Ecore (`EString`), Java
(`int`, `boolean`...), Enterprise Architect (`EAJava_int`) and SQLAlchemy (`String`, `Numeric`...) are recognized.

| UML type | Django field |
| --- | --- |
| `String`, `str`, `varchar`, `char` | `CharField(max_length=255)` |
| `Text`, `clob`, `memo` | `TextField` |
| `Integer`, `int` | `IntegerField` |
| `short`, `smallint`, `byte` | `SmallIntegerField` |
| `long`, `BigInteger` | `BigIntegerField` |
| `UnlimitedNatural`, `natural` | `PositiveIntegerField` |
| `Boolean`, `bool` | `BooleanField` |
| `Real`, `float`, `double` | `FloatField` |
| `Decimal`, `Numeric`, `Money`, `BigDecimal` | `DecimalField(max_digits=10, decimal_places=2)` |
| `Date` | `DateField` |
| `DateTime`, `Timestamp` | `DateTimeField` |
| `Time` | `TimeField` |
| `Duration`, `TimeDelta` | `DurationField` |
| `Email`, `URL`/`URI`, `Slug`, `UUID` | `EmailField`, `URLField`, `SlugField`, `UUIDField` |
| `File`, `FileData`, `Image` | `FileField` / `ImageField` (`upload_to='<model>/<field>/'`; `Pillow` is added to the requirements) |
| `JSON`, `dict`, `map` | `JSONField` |
| `Binary`, `bytes`, `blob` | `BinaryField` |
| `IPAddress` | `GenericIPAddressField` |
| Enumeration | `CharField(max_length=<longest literal>, choices=<Enum>.choices)` |
| Structured DataType (with attributes) | `JSONField` |
| Class of the model | A relationship (see *Associations*) |
| Anything else / no type | `CharField(max_length=255)` + warning |

The Django field can be chosen explicitly with the tagged value `field_type` (e.g. `SlugField`, `TextField`) or by
applying a stereotype named after the field class (e.g. `<<EmailField>>`). Only standard Django field classes are
accepted.

### Multiplicity

| Multiplicity | Result |
| --- | --- |
| `1` (default) | Required field |
| `0..1` | Text/file fields: `blank=True`; other fields: `null=True, blank=True` |
| `*`, `0..*`, `1..*` | `JSONField(default=list)` holding a list |

### Primary keys

An attribute is a primary key when it has `isID="true"` (the "ID" checkbox of the attribute in most tools), the
tagged value `primary_key = true`, or is named `id`.

* Integer `id`: omitted, as Django creates it automatically.
* Other integer keys: `AutoField(primary_key=True)` (`BigAutoField`/`SmallAutoField` for long/short).
* `UUID`: `UUIDField(primary_key=True, default=uuid.uuid4, editable=False)`.
* Anything else: the field with `primary_key=True`.
* Only one key per model (the others become `unique=True`), and none in subclasses of concrete models.

### Default values

UML default values (`defaultValue`) and the tagged value `default` are converted according to the field:
booleans (`true`/`false`), integers, floats, decimals (`decimal.Decimal('9.90')`), strings, enumeration literals
(`Status.ACTIVE`) and `now`/`today` for dates (`timezone.now` / `datetime.date.today`). Values that can't be converted
(and UML expressions) are dropped with a warning.

### Attribute tagged values

| Tagged value | Field option |
| --- | --- |
| `null` (or `nullable`), `blank`, `unique`, `db_index` (or `index`), `primary_key`, `editable`, `auto_now`, `auto_now_add` | same option, `True`/`False` |
| `max_length`, `max_digits`, `decimal_places` | same option, integer |
| `verbose_name` (or `title`), `help_text` (or `description`), `db_column`, `db_comment`, `upload_to` | same option, string |
| `default` | `default` (see above) |
| `field_type` | Django field class |

The attribute comment is used as `help_text` when there's no `help_text` tagged value. Values are always written as
Python literals, so tagged values can't inject code.

## Associations

Only binary associations are supported. The kind of relationship depends on the upper multiplicities of the ends:

| End A | End B | Result |
| --- | --- | --- |
| `1` / `0..1` | `*` | `ForeignKey` on B, pointing to A |
| `*` | `*` | `ManyToManyField` on the source class (the class the association is navigated from) |
| `1` / `0..1` | `1` / `0..1` | `OneToOneField` on the part of a composition, else on the side whose counterpart is mandatory, else on the source |

* Field name: the role name of the referenced end (e.g. `publisher`), otherwise the referenced class name
  (pluralized for many-to-many).
* `related_name`: the role name of the other end (e.g. `books`), when it has one.
* Optional references (`0..1`): `null=True, blank=True`; many-to-many with lower bound 0: `blank=True` (with lower
  bound 1, forms and the API require at least one object).
* `on_delete`: `CASCADE` for compositions, `SET_NULL` for optional references, `PROTECT` otherwise. The generated
  delete pages show a message instead of failing when an object is protected. Override with the tagged value
  `on_delete` (`CASCADE`, `PROTECT`, `RESTRICT`, `SET_NULL`, `SET_DEFAULT`, `DO_NOTHING`).
* Self-associations use `'self'`.
* Reverse accessor clashes (e.g. two foreign keys to the same model without role names) are solved by generating
  explicit `related_name`s; related names in abstract models get a `%(class)s` prefix.
* Tagged values of the association and of the referenced end (`verbose_name`, `help_text`, `related_name`,
  `on_delete`, `db_index`...) are applied to the field.

Navigation direction in XMI: the navigable end (owned by a class, or listed in `navigableOwnedEnd`) is the target; if
both or neither are navigable, the first `memberEnd` is the source.

Other cases:

* An attribute typed by a class without an association is treated as a directed association from its class (with
  `aggregation="composite"`, as a composition).
* An association class becomes a model with a mandatory `ForeignKey` to each participant.
* In Visual Paradigm XML, the association goes from `EndRelationshipFromMetaModelElement` to
  `EndRelationshipToMetaModelElement` and is named after the association; without multiplicities it is a required
  `ForeignKey` in the source class.

## Operations

The operations (methods) of a class become methods of its generated model class, in Django, FastAPI and Spring
Boot. They are read from XMI (`ownedOperation`), Visual Paradigm (`Operation`) and Mermaid diagrams
([syntax](usage.md#markdown-with-mermaid-class-diagrams)). The generator does not know what an operation does, so each
method only raises an error when it is called (`NotImplementedError` in Python, `UnsupportedOperationException` in
Java) with the message `<Class>.<method> is not implemented yet`. It is a starting point: write the body in the
generated class.

**Generating the application again deletes the folder, and with it the code you wrote in these methods.** Copy it
elsewhere (or into version control) before generating again.

| Operation | Generated method |
| --- | --- |
| Name `lateFee` / `late_fee` | `late_fee` in Python, `lateFee` in Java (reserved words get a trailing `_`) |
| Parameters `(days: Integer)` | `days: int` in Python, `Integer days` in Java; a parameter without a type is `typing.Any` / `Object` |
| Return type `Real` | `-> float` / `Double`; no return type (or `void`) is `-> None` / `void` |
| Multiplicity `*` of a parameter or of the result | `list[...]` in Python, `List<...>` in Java |
| Type that is a class or an enumeration of the model | The generated model (written as a string in Python) or enum |
| Unknown type | `typing.Any` / `Object`, with a warning |
| Documentation | Docstring / Javadoc |
| Static | `@staticmethod` / `static` |
| Abstract | An ordinary method that raises the same error: the class can still be instantiated |

Types follow [the table of attribute types](#types). Methods are only in the model classes: they are not endpoints of
the API, they do not appear in the pages, the admin site or the React interface, and they do not change the database.

An operation is **not generated** (with a warning that names the class and the operation) when it would replace
something the generated code depends on, so the application keeps working. The three frameworks skip the same ones:

* names of methods of the framework (`save`, `delete`, `clean`, `full_clean`, `get_absolute_url`,
  `get_<field>_display`... for Django) and of `java.lang.Object` (`toString`, `equals`, `hashCode`...) or of the
  generated entities (`primaryKey`);
* names of a field, of its `<field>_id` column or of the reverse accessor of a relationship;
* special names (`__init__`...) and names that have no letters or digits;
* every operation with the name of one already generated in the class (overloads);
* an operation that redefines a method of a parent class with other parameters or another return type (the same
  signature is a valid override).

Getters and setters of the attributes of the class (`getTitle()`, `setTitle(title)`) are skipped **without a
warning** (only visible with `-v`): UML tools often add them to every attribute and the generator already writes them.

## Mermaid class diagrams

What the reader of Markdown files ([usage.md](usage.md#markdown-with-mermaid-class-diagrams)) makes of each element.
The result is the same model an XMI file would give, so everything above applies.

| Mermaid | UML |
| --- | --- |
| `class A` / `class A { ... }` / `A : +Type name` | Class `A` (names are `\w+`; `class A["Label"]` and `:::style` keep the name `A`) |
| `+String title`, `-int pages`, `#Date d`, `~Type t` | Attribute with that type (the visibility is ignored); a type with spaces, arguments or `~` is rejected |
| `+Date born [0..1]`, `+String tags [*]` | Attribute with that multiplicity (`1` when omitted) |
| `+int count$` | Static attribute (no column) |
| `<<abstract>>` | Abstract class |
| `<<enumeration>>` / `<<enum>>` | Enumeration; each member is a literal (any text, `on loan` is one literal). An attribute typed by it is a choice |
| `<<datatype>>` | Data type, not a class: attributes typed by it are stored as JSON, as for a UML data type |
| `<<name>>` (any other) | Stereotype `name` of the class (`<<view_class>>` limits the pages to those classes) |
| `A <\|-- B`, `B --\|> A` | Generalization: `A` is the parent of `B` |
| `A "m1" --> "m2" B : role` | Association from `A` to `B`: `m2` is the multiplicity of the `B` end, `m1` of the `A` end, `role` the name of the `B` end. `B "m2" <-- "m1" A : role` is the same association |
| `A -- B`, `A <--> B` | The same association, with `A` as the source |
| `A "1" *-- "*" B` | `B` is a composite part of `A` (`on_delete=CASCADE`); `B --* A` makes the first class (`B`) the part |
| `A o-- B`, `A --o B` | Aggregation: a plain association |
| `A ..> B`, `A ..\|> B`, `A .. B` | Ignored with a warning |
| `+Author author` (an attribute typed by a class) | Directed association, as in XMI |
| `note for A "text"` | Documentation of `A` (the block's `documentation` wins) |

Multiplicities accept `n`, `0..1`, `*`, `1..*`, `2..5`, and the words of the Mermaid documentation: `many` and `n`
(`*`), `0..n` (`0..*`) and `1..n` (`1..*`). The name of the project is `project` in the metadata block, else the
title in the front matter of the diagram, else the first `# heading`, else the file name.

The `yaml uml2fmw` block fills what Mermaid cannot say: its keys become documentation, stereotypes and tagged values
of the project, classes, attributes and associations (see [usage.md](usage.md#markdown-with-mermaid-class-diagrams)).
Tagged values written in the block are the ones of [Attribute tagged values](#attribute-tagged-values) and of the
class and association tables, so a Markdown model can express everything an XMI model can.

## Django

The schema is rendered as described in the tables above (Django's own vocabulary). The generated project is
described in [frameworks/django.md](frameworks/django.md).

## FastAPI (SQLAlchemy + Pydantic)

`uml2fmw MODEL --framework fastapi` renders the same schema with SQLAlchemy 2.0 and Pydantic v2
(`uml2fmw/targets/fastapi/context.py`). The generated project is described in
[frameworks/fastapi-react.md](frameworks/fastapi-react.md).

| Schema | SQLAlchemy (`backend/app/models.py`) |
| --- | --- |
| Concrete model | Declarative class, table named after `db_table`/`tablename` or the class in snake_case |
| Abstract model | Not generated: its fields are copied into each concrete subclass |
| Inheritance between concrete models | Joined table inheritance: the child table's primary key references the parent's; the root table has an `entity_type` column telling the class of each row |
| Automatic primary key | `id: Mapped[int]` (autoincrement) |
| Explicit primary key | The attribute, with `primary_key=True`; `UUID` keys get `default=uuid.uuid4` |
| `CharField`, `EmailField`, `URLField`, `SlugField`, `FileField` | `sa.String(max_length)`; files are stored as paths (no upload support) |
| `TextField` / `IntegerField` / `BigIntegerField` / `BooleanField` / `FloatField` | `sa.Text` / `sa.Integer` / `sa.BigInteger` / `sa.Boolean` / `sa.Float` |
| `DecimalField` | `sa.Numeric(max_digits, decimal_places)` |
| `DateField` / `DateTimeField` / `TimeField` / `DurationField` | `sa.Date` / `sa.DateTime(timezone=True)` / `sa.Time` / `sa.Interval` |
| `UUIDField` / `JSONField` / `BinaryField` | `sa.Uuid` / `sa.JSON` / `sa.LargeBinary` (not exposed by the API) |
| Choices | `enum.Enum` subclass in `enums.py`, stored by value (`sa.Enum(..., native_enum=False)`) |
| `unique`, `db_index`, `db_column`, `db_comment` | `unique=True`, `index=True`, column name, `comment=` |
| Defaults | `default=` (Python side); `now`/`auto_now_add` -> current UTC time, `auto_now` -> also `onupdate`; optional text without default -> `''` |
| `ForeignKey` / `OneToOneField` | `<name>_id` column with `sa.ForeignKey(..., ondelete=...)` (+ `unique=True` for one-to-one) and a `relationship()` named `<name>` |
| `on_delete` | `ondelete`: `CASCADE` -> `CASCADE`, `SET_NULL` -> `SET NULL`, `PROTECT`/`RESTRICT` -> `RESTRICT`. Enforced by the database (the application turns foreign keys on for SQLite) |
| `ManyToManyField` | Association table `<table>_<field>` with a foreign key to each side (`ondelete='CASCADE'`) and a `relationship(secondary=...)` |
| `related_name` | Not used: only the forward side of each relationship is declared |
| `ordering` | Order of the list endpoint |
| `__str__` | Same rule as Django; used as the label of related objects in the API |

Pydantic schemas (`backend/app/schemas.py`), for each model:

| Schema | Used for | Contents |
| --- | --- | --- |
| `<Model>Create` | `POST /api/<models>` | Editable fields. Required unless nullable, with a default or optional text. Foreign keys as `<name>_id`, many-to-many as `<singular>_ids` (e.g. `author_ids`) |
| `<Model>Update` | `PATCH /api/<models>/<pk>` | The same fields, all optional; primary keys can't be changed |
| `<Model>Read` | Responses | Every field; foreign keys as `<name>_id` plus `<name>: {pk, label}`; many-to-many as a list of `{pk, label}` |

Validation follows the model: `max_length`, `max_digits`/`decimal_places`, `ge=0` for positive integers,
`min_length=1` for `1..*` many-to-many. Verbose names and help texts become the `title` and `description` of the
fields in the OpenAPI documentation.

Endpoints: every concrete model (not only the `view_class` ones, as the frontend needs them to choose related
objects) gets `GET` (list, paginated with `offset`/`limit`, `limit` up to 1000), `POST`, and `GET`/`PATCH`/`DELETE`
by primary key, under `/api/<plural-kebab-case name>` (e.g. `/api/order-items`). Errors: `404` unknown object, `422`
invalid data or unknown related objects, `409` database constraint violated (duplicated unique value, object
referenced by others...).

## Spring Boot (JPA + Flyway)

`uml2fmw MODEL --framework spring` renders the same schema as a Spring Boot 4 application in Java 21
(`uml2fmw/targets/spring/context.py`), with the same REST API as FastAPI (so the same React frontend). The generated
project is described in [frameworks/spring-boot.md](frameworks/spring-boot.md).

| Schema | Java / JPA |
| --- | --- |
| Concrete model | `@Entity` class in `domain/` with getters and setters, `@Table(name = ...)` (same table names as FastAPI) |
| Abstract model | `@MappedSuperclass` |
| Inheritance between concrete models | `@Inheritance(strategy = JOINED)`; the root has an `entity_type` discriminator column |
| Class names | Java keywords and names of the imported types (`Record`, `Entity`, `List`, `Application`...) get a `Model` suffix (`Choice` for enumerations) |
| Automatic primary key | `Long id` with `@GeneratedValue(strategy = IDENTITY)` |
| `UUID` primary key | `UUID` generated by Hibernate |
| Text fields / `TextField` | `String` (`varchar(max_length)` / `clob`, `text` in PostgreSQL) |
| `IntegerField` / `SmallIntegerField` / `BigIntegerField` | `Integer` / `Short` / `Long` |
| `BooleanField` / `FloatField` / `DecimalField` | `Boolean` / `Double` / `BigDecimal` (`precision`, `scale`) |
| `DateField` / `DateTimeField` / `TimeField` / `DurationField` | `LocalDate` / `LocalDateTime` (UTC) / `LocalTime` / `Duration` |
| `UUIDField` / `JSONField` / `BinaryField` | `UUID` / `String` holding the JSON text / `byte[]` (not exposed by the API) |
| Choices | Java `enum` whose constants keep the UML values (`ON_LOAN("on loan")`), stored and sent as the value |
| `ForeignKey` / `OneToOneField` | `@ManyToOne` / `@OneToOne` (`fetch = LAZY`) with `@JoinColumn(name = "<name>_id")` |
| `ManyToManyField` | `@ManyToMany` with `@JoinTable` (same table as FastAPI) |
| `on_delete` | `ON DELETE` rule of the foreign key in the migration, as in FastAPI |
| Validation | `@NotNull`, `@Size`, `@Digits`, `@PositiveOrZero` on the request records, with readable messages (`422`) |

The database schema is created by Flyway from generated SQL migrations
(`src/main/resources/db/migration/{h2,postgresql}/V1__initial_schema.sql`, including the users, sessions and
audit tables); Hibernate only validates it (`ddl-auto=validate`). Records (`dto/`) define `<Model>Create`,
`<Model>Update` and `<Model>Read` with the same JSON field names as the Pydantic schemas (snake_case, `<name>_id`,
`<singular>_ids`). The Java package is `com.example.<package>` unless `--java-package` is given.

## React

`--frontend react` (the default with FastAPI and Spring Boot) generates a TypeScript application whose pages are generic components
driven by a configuration of the models (`frontend/src/generated/models.ts`):

| Field | Input | Display |
| --- | --- | --- |
| Text (`max_length`) | `<input type="text" maxlength>` (`email`, `url` types for those fields) | text |
| `TextField` / JSON | `<textarea>` (JSON is parsed before sending) | text / JSON |
| Integer / float / decimal | `<input type="number">` (step from `decimal_places`) | number |
| Boolean | checkbox | Yes / No |
| Date / date-time / time | `<input type="date">` / `datetime-local` / `time` | ISO date / local date and time |
| Choices | `<select>` with the labels of the enumeration | label |
| Foreign key / one-to-one | `<select>` with the related objects | link to the related object |
| Many-to-many | `<select multiple>` | links to the related objects |

Required fields are marked with `*`; primary keys can be typed when creating and are read-only afterwards; fields
that can't be edited (automatic timestamps, generated keys) are only displayed. The list page shows the
representation of each object plus up to six fields. The menu lists the `view_class` models (or all of them) that
the user may view; the *New*, *Edit* and *Delete* buttons only appear for users allowed to use them. Users with the
`admin` role also get the *Users* and *Audit log* pages.
