# -*- coding: utf-8 -*-
"""Rendering of the schema as Spring Boot code (uml2fmw.targets.spring.context)."""

import pytest

from support import LIBRARY_XMI, MANY, Enumeration, EnumerationLiteral, Generalization, assoc, attr, cls, end, \
    project
from uml2fmw.targets.spring.context import SpringApp, camel_case, constraint_name
from uml2fmw.readers import load_project


def build(*classes, **kwargs):
    return SpringApp(project(classes, **kwargs))


def entity(app, name):
    return next(m for m in app.models if m.name == name)


def field(app, entity_name, field_name):
    return next(f for f in entity(app, entity_name).fields if f.name == field_name)


def test_names():
    assert camel_case('full_name') == 'fullName' and camel_case('f_1st') == 'f1st'
    app = build(cls('Entity', attr('default', 'String'), attr('firstName')), cls('List'), cls('Book'))
    assert [m.java_name for m in app.models] == ['EntityModel', 'ListModel', 'Book']  # shadow Java types
    assert field(app, 'Entity', 'default').java_name == 'defaultValue'              # Java keyword
    assert field(app, 'Entity', 'first_name').java_name == 'firstName'


def test_java_package():
    app = build(cls('Book'))
    assert app.java_package == 'com.example.test_app' and app.java_path == 'com/example/test_app'
    assert SpringApp(project([cls('Book')]), 'org.acme.shop').java_package == 'org.acme.shop'
    for invalid in ('Org.acme', 'org..acme', 'org.new', 'org.acme-shop'):
        with pytest.raises(ValueError):
            SpringApp(project([cls('Book')]), invalid)


@pytest.mark.parametrize('uml_type, h2, postgresql', [
    ('String(50)', 'varchar(50)', 'varchar(50)'), ('Text', 'clob', 'text'), ('Integer', 'integer', 'integer'),
    ('long', 'bigint', 'bigint'), ('Boolean', 'boolean', 'boolean'), ('Real', 'float(53)', 'float(53)'),
    ('Numeric(8, 3)', 'numeric(8,3)', 'numeric(8,3)'), ('Date', 'date', 'date'),
    ('DateTime', 'timestamp(6)', 'timestamp(6)'), ('Time', 'time(0)', 'time(0)'), ('UUID', 'uuid', 'uuid'),
    ('JSON', 'clob', 'text'), ('Duration', 'numeric(21,0)', 'numeric(21,0)'),
])
def test_sql_types_match_hibernate(uml_type, h2, postgresql):
    value = field(build(cls('Thing', attr('value', uml_type))), 'Thing', 'value')
    assert (value.sql_type('h2'), value.sql_type('postgresql')) == (h2, postgresql)


def test_jpa_attributes():
    enum = Enumeration('E', 'Status', [EnumerationLiteral('a', 'on loan')])
    app = build(cls('Customer'), cls('Tag'),
                cls('Order', attr('number', 'String(10)'), attr('total', 'Numeric(8, 2)', default='0'),
                    attr('notes', 'Text', lower=0), attr('status', 'Status', type_id='E', type_kind='enumeration',
                                                         default_literal='on loan')),
                enumerations=[enum], associations=[
                    assoc('a', end('Order', 'orders', 0, MANY), end('Customer', 'customer', 0, 1)),
                    assoc('b', end('Order', upper=MANY), end('Tag', 'tags', 0, MANY))])
    order = entity(app, 'Order')
    blocks = dict((block[-1].split()[2].rstrip(';'), block) for block in order.attribute_blocks)
    assert blocks['number'] == ['@Column(name = "number", nullable = false, length = 10)', 'private String number;']
    assert blocks['total'][-1] == 'private BigDecimal total = new BigDecimal("0");'
    assert blocks['notes'][0] == '@JdbcTypeCode(SqlTypes.LONG32VARCHAR)'
    assert blocks['status'][0] == '@Convert(converter = Status.Converter.class)'
    assert blocks['status'][-1] == 'private Status status = Status.ON_LOAN;'
    assert blocks['customer'] == ['@ManyToOne(fetch = FetchType.LAZY)', '@JoinColumn(name = "customer_id")',
                                  'private Customer customer;']
    assert blocks['tags'][1] == ('@JoinTable(name = "order_tags", joinColumns = @JoinColumn(name = "order_id"), '
                                 'inverseJoinColumns = @JoinColumn(name = "tag_id"))')
    assert app.choices[0].constants == ['ON_LOAN("on loan")']


def test_dto_components():
    app = build(cls('Tag'), cls('Book', attr('title', 'String(200)'), attr('pages', 'Integer', lower=0),
                                attr('price', 'Numeric(6, 2)')),
                associations=[assoc('a', end('Book', upper=MANY), end('Tag', 'tags', 1, MANY))])
    book = entity(app, 'Book')
    create = book.create_components
    assert create[0] == ('@JsonProperty("title") @NotNull(message = "Field required") '
                         '@Size(max = 200, message = "At most 200 characters.") String title')
    assert create[1] == '@JsonProperty("pages") Integer pages'
    assert '@Digits(integer = 4, fraction = 2' in create[2]
    assert create[3] == ('@JsonProperty("tag_ids") @NotNull(message = "Field required") '
                         '@Size(min = 1, message = "Select at least one.") List<Long> tagIds')
    assert '@NotNull' not in ' '.join(book.update_components)
    assert book.read_components[0] == '@JsonProperty("id") Long id'
    assert '@JsonFormat(shape = JsonFormat.Shape.STRING) BigDecimal price' in book.read_components[3]


def test_joined_inheritance_and_mapped_superclasses():
    app = build(cls('Stamped', attr('created', 'DateTime', tags={'auto_now_add': 'true'}), is_abstract=True),
                cls('Vehicle', attr('plate', 'String(10)', is_id=True)), cls('Car', attr('doors', 'Integer')),
                generalizations=[Generalization('g1', 'Stamped', 'Vehicle'), Generalization('g2', 'Vehicle', 'Car')])
    stamped, vehicle, car = (entity(app, n) for n in ('Stamped', 'Vehicle', 'Car'))
    assert stamped.class_annotations == ['@MappedSuperclass']
    assert stamped.class_declaration == 'public abstract class Stamped implements Identified {'
    assert vehicle.class_annotations == ['@Entity', '@Table(name = "vehicle")',
                                         '@Inheritance(strategy = InheritanceType.JOINED)',
                                         '@DiscriminatorColumn(name = "entity_type", length = 50)',
                                         '@DiscriminatorValue("vehicle")']
    assert vehicle.class_declaration == 'public class Vehicle extends Stamped {'
    assert car.class_annotations[-2:] == ['@PrimaryKeyJoinColumn(name = "plate")', '@DiscriminatorValue("car")']
    assert [f.name for f in stamped.timestamp_fields] == ['created']
    assert car.pk_java_type == 'String'
    creates, alters = car.sql_statements('postgresql')
    assert '"plate" varchar(10) not null' in creates[0]
    assert alters[0].endswith('references "vehicle" ("plate") on delete cascade')


def test_migration():
    app = SpringApp(load_project(LIBRARY_XMI))
    for dialect in ('h2', 'postgresql'):
        sql = app.migration(dialect)
        assert 'create table "book" (' in sql and 'create table "book_authors" (' in sql
        assert 'create table "auth_user" (' in sql and 'create table "audit_log" (' in sql
        assert ('alter table "book" add constraint "fk_book_publisher_id" foreign key ("publisher_id") '
                'references "publisher" ("id") on delete set null') in sql
        assert 'references "book" ("id") on delete cascade' in sql   # composition (Copy.book)
        assert 'references "copy" ("id") on delete restrict' in sql   # PROTECT (Loan.copy)
    assert '"biography" clob not null' in app.migration('h2')
    assert '"biography" text not null' in app.migration('postgresql')
    assert constraint_name('fk', 'x' * 80, 'y') != constraint_name('fk', 'x' * 80, 'z')
    assert len(constraint_name('fk', 'x' * 80, 'y')) <= 63


def test_permissions_and_test_spec_sources():
    app = SpringApp(load_project(LIBRARY_XMI))
    assert 'new Role("admin", "Admin", "Every permission, users and audit log")' in app.roles_source
    assert 'Map.entry("books", Map.of("create", Set.of("admin", "editor"), "delete", Set.of("admin")' \
        in app.permissions_source
    assert 'new RefSpec("author_ids", "authors", true, true)' in app.test_spec_source
