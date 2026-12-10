# -*- coding: utf-8 -*-
"""Rules used to map UML elements to Django models (uml2fmw.targets.django.context)."""

import pytest

from support import (EA_XMI, EDGE_XMI, LIBRARY_XMI, MANY, Enumeration, EnumerationLiteral, Generalization, assoc,
                     attr, cls, end, project, tags)
from uml2fmw.mapping.schema import class_name, field_name, normalize_type, pluralize
from uml2fmw.readers import load_project
from uml2fmw.targets.django.context import DjangoApp


def build(*classes, **kwargs):
    return DjangoApp(project(classes, **kwargs))


def model(app, name):
    return next(m for m in app.models if m.name == name)


def field(app, model_name, field_name):
    return next(f for f in model(app, model_name).fields if f.name == field_name)


def definition(app, model_name, field_name):
    return field(app, model_name, field_name).definition


# ------------------------------------------------------------------- helpers
@pytest.mark.parametrize('name, expected', [
    ('String', ('string', [])), ('String(50)', ('string', ['50'])), ('Numeric(10, 2)', ('numeric', ['10', '2'])),
    ('sqlalchemy.Integer', ('integer', [])), ('Date Time', ('datetime', [])),
])
def test_normalize_type(name, expected):
    assert normalize_type(name) == expected


@pytest.mark.parametrize('name, expected', [
    ('firstName', 'first_name'), ('class', 'class_field'), ('pk', 'pk_field'), ('1st', 'f_1st'),
    ('name_', 'name'), ('a__b', 'a_b'), ('', 'field'), ('objects', 'objects_field'), ('check', 'check_field'),
    ('save', 'save_field'),
])
def test_field_name(name, expected):
    assert field_name(name) == expected


def test_class_name():
    used = set()
    assert [class_name(n, used) for n in ('Book', 'book', 'order item', 'models', 'list', 'class', 'Endereço')] == \
        ['Book', 'book2', 'OrderItem', 'Models', 'List', 'Class', 'Endereco']
    used = {'status'}
    assert class_name('Status', used, 'Choices', on_clash='suffix') == 'StatusChoices'


def test_pluralize():
    assert [pluralize(w) for w in ('book', 'category', 'box', 'key')] == ['books', 'categories', 'boxes', 'keys']


# -------------------------------------------------------------- plain fields
@pytest.mark.parametrize('uml_type, expected', [
    ('String', "models.CharField(max_length=255)"),
    ('String(50)', "models.CharField(max_length=50)"),
    ('Text', "models.TextField()"),
    ('Integer', "models.IntegerField()"),
    ('int', "models.IntegerField()"),
    ('long', "models.BigIntegerField()"),
    ('UnlimitedNatural', "models.PositiveIntegerField()"),
    ('Boolean', "models.BooleanField()"),
    ('Real', "models.FloatField()"),
    ('Numeric(10, 3)', "models.DecimalField(max_digits=10, decimal_places=3)"),
    ('Decimal', "models.DecimalField(max_digits=10, decimal_places=2)"),
    ('Date', "models.DateField()"),
    ('DateTime', "models.DateTimeField()"),
    ('Time', "models.TimeField()"),
    ('Email', "models.EmailField()"),
    ('URL', "models.URLField()"),
    ('UUID', "models.UUIDField()"),
    ('JSON', "models.JSONField()"),
    ('FileData', "models.FileField(upload_to='thing/value/')"),
])
def test_attribute_types(uml_type, expected):
    app = build(cls('Thing', attr('value', uml_type)))
    assert definition(app, 'Thing', 'value') == expected


def test_unknown_and_missing_types_fall_back_to_charfield():
    app = build(cls('Thing', attr('a', 'Gizmo'), attr('b', None)))
    assert definition(app, 'Thing', 'a') == 'models.CharField(max_length=255)'
    assert definition(app, 'Thing', 'b') == 'models.CharField(max_length=255)'
    assert any('Gizmo' in w for w in app.warnings) and any('has no type' in w for w in app.warnings)


def test_optional_attributes():
    app = build(cls('Thing', attr('name', lower=0), attr('size', 'Integer', lower=0), attr('flag', 'Boolean', lower=0)))
    assert definition(app, 'Thing', 'name') == 'models.CharField(max_length=255, blank=True)'
    assert definition(app, 'Thing', 'size') == 'models.IntegerField(null=True, blank=True)'
    assert definition(app, 'Thing', 'flag') == 'models.BooleanField(null=True, blank=True)'


def test_multi_valued_attribute_is_json():
    app = build(cls('Thing', attr('tags', 'String(20)', lower=0, upper=MANY)))
    f = field(app, 'Thing', 'tags')
    assert f.definition == 'models.JSONField(blank=True, default=list)'
    assert f.comment == 'multi-valued String(20) attribute'


def test_tagged_values_become_options():
    app = build(cls('Thing', attr('code', tags={
        'max_length': '10', 'unique': 'true', 'db_index': 'True', 'verbose_name': "Client's code",
        'help_text': 'Use "caps" & digits', 'ignored_tag': 'x'})))
    assert definition(app, 'Thing', 'code') == (
        "models.CharField(max_length=10, unique=True, db_index=True, verbose_name=\"Client's code\", "
        "help_text='Use \"caps\" & digits')")


def test_sqlalchemy_style_tagged_values_are_understood():
    app = build(cls('Thing', attr('size', 'Integer', tags={'nullable': 'True', 'title': 'Size',
                                                           'description': 'In cm'})))
    assert definition(app, 'Thing', 'size') == \
        "models.IntegerField(null=True, blank=True, verbose_name='Size', help_text='In cm')"


def test_invalid_tagged_values_are_reported():
    app = build(cls('Thing', attr('a', tags={'unique': 'perhaps', 'max_length': 'big'})))
    assert definition(app, 'Thing', 'a') == 'models.CharField(max_length=255)'
    assert len(app.warnings) == 2


def test_field_class_override():
    app = build(cls('Thing', attr('slug', tags={'field_type': 'SlugField'}), attr('mail', stereotypes=['EmailField']),
                    attr('other', tags={'field_type': 'os.system'})))
    assert definition(app, 'Thing', 'slug') == 'models.SlugField()'
    assert definition(app, 'Thing', 'mail') == 'models.EmailField()'
    assert definition(app, 'Thing', 'other') == 'models.CharField(max_length=255)'
    assert any('os.system' in w for w in app.warnings)


def test_documentation_becomes_help_text():
    app = build(cls('Thing', attr('a', documentation='The "a" value.')))
    assert definition(app, 'Thing', 'a') == "models.CharField(max_length=255, help_text='The \"a\" value.')"


@pytest.mark.parametrize('uml_type, default, expected', [
    ('Boolean', 'true', 'True'), ('Integer', '42', '42'), ('Real', '1.5', '1.5'),
    ('Decimal', '9.90', "decimal.Decimal('9.90')"), ('String', 'abc', "'abc'"), ('String', '"quoted"', "'quoted'"),
    ('DateTime', 'now()', 'timezone.now'), ('Date', 'today', 'datetime.date.today'),
])
def test_default_values(uml_type, default, expected):
    app = build(cls('Thing', attr('value', uml_type, default=default)))
    assert field(app, 'Thing', 'value').options['default'] == expected


def test_invalid_default_values_are_dropped():
    app = build(cls('Thing', attr('n', 'Integer', default='many'), attr('flag', 'Boolean', default='maybe')))
    assert 'default' not in field(app, 'Thing', 'n').options
    assert 'default' not in field(app, 'Thing', 'flag').options
    assert len(app.warnings) == 2


def test_imports_needed_by_defaults():
    app = build(cls('Thing', attr('price', 'Decimal', default='1'), attr('at', 'DateTime', default='now')))
    assert app.imports == {'decimal', 'timezone'}


def test_static_and_derived_attributes_are_skipped():
    app = build(cls('Thing', attr('a'), attr('b', is_static=True), attr('c', is_derived=True)))
    assert [f.name for f in model(app, 'Thing').fields] == ['a']


# -------------------------------------------------------------- primary keys
def test_integer_id_is_left_to_django():
    app = build(cls('Thing', attr('id', 'Integer', tags={'primary_key': 'True'}), attr('name')))
    assert [f.name for f in model(app, 'Thing').fields] == ['name']


def test_explicit_primary_keys():
    app = build(cls('A', attr('code', 'Integer', tags={'primary_key': 'True'})),
                cls('B', attr('isbn', is_id=True)),
                cls('C', attr('uid', 'UUID', tags={'primary_key': 'true'})),
                cls('D', attr('id', 'String(5)')))
    assert definition(app, 'A', 'code') == 'models.AutoField(primary_key=True)'
    assert definition(app, 'B', 'isbn') == 'models.CharField(max_length=255, primary_key=True)'
    assert definition(app, 'C', 'uid') == 'models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)'
    assert definition(app, 'D', 'id') == 'models.CharField(max_length=5, primary_key=True)'
    assert 'uuid' in app.imports


def test_second_primary_key_becomes_unique():
    app = build(cls('A', attr('a', is_id=True), attr('b', is_id=True)))
    assert definition(app, 'A', 'b') == 'models.CharField(max_length=255, unique=True)'


def test_child_primary_key_is_dropped():
    app = build(cls('Parent', attr('name')), cls('Child', attr('code', is_id=True)),
                generalizations=[Generalization('g', 'Parent', 'Child')])
    assert model(app, 'Child').fields == []
    assert any('inherits the key' in w for w in app.warnings)


# --------------------------------------------------------------- enumerations
def test_enumerations_become_text_choices():
    enum = Enumeration('E', 'Order status', [EnumerationLiteral('l1', 'new'), EnumerationLiteral('l2', 'in transit'),
                                             EnumerationLiteral('l3', '2nd try')])
    status = attr('status', 'Order status', type_id='E', type_kind='enumeration', default_literal='in transit')
    app = build(cls('Order', status), enumerations=[enum])
    choices = app.choices[0]
    assert choices.name == 'OrderStatus'
    assert choices.lines == ["NEW = 'new', 'New'", "IN_TRANSIT = 'in transit', 'In transit'",
                             "VALUE_2ND_TRY = '2nd try', '2nd try'"]
    assert definition(app, 'Order', 'status') == \
        'models.CharField(max_length=10, choices=OrderStatus.choices, default=OrderStatus.IN_TRANSIT)'


def test_enumeration_name_clashing_with_a_class():
    enum = Enumeration('E', 'Status', [EnumerationLiteral('l', 'on')])
    app = build(cls('Status', attr('status', 'Status', type_id='E', type_kind='enumeration')), enumerations=[enum])
    assert app.choices[0].name == 'StatusChoices'


# ------------------------------------------------------------- relationships
def test_one_to_many_foreign_key_on_the_many_side():
    app = build(cls('Customer'), cls('Order'),
                associations=[assoc('a', end('Customer', 'customer'), end('Order', 'orders', 0, MANY))])
    assert definition(app, 'Order', 'customer') == \
        "models.ForeignKey('Customer', on_delete=models.PROTECT, related_name='orders')"
    assert model(app, 'Customer').fields == []


def test_optional_foreign_key_uses_set_null():
    app = build(cls('Customer'), cls('Order'),
                associations=[assoc('a', end('Order', lower=0, upper=MANY), end('Customer', 'buyer', 0, 1))])
    assert definition(app, 'Order', 'buyer') == \
        "models.ForeignKey('Customer', on_delete=models.SET_NULL, null=True, blank=True)"


def test_composition_cascades():
    # UML: the composite end is typed by the part (Line), the opposite end is the whole (Invoice).
    app = build(cls('Invoice'), cls('Line'),
                associations=[assoc('a', end('Invoice', 'invoice'),
                                    end('Line', 'lines', 0, MANY, aggregation='composite'))])
    assert definition(app, 'Line', 'invoice') == \
        "models.ForeignKey('Invoice', on_delete=models.CASCADE, related_name='lines')"


def test_many_to_many_on_the_source():
    app = build(cls('Book'), cls('Author'),
                associations=[assoc('a', end('Book', 'books', 0, MANY), end('Author', 'authors', 1, MANY))])
    assert definition(app, 'Book', 'authors') == "models.ManyToManyField('Author', related_name='books')"
    tags_end = end('Tag', lower=0, upper=MANY)
    app = build(cls('Book'), cls('Tag'), associations=[assoc('a', end('Book', upper=MANY), tags_end)])
    assert definition(app, 'Book', 'tags') == "models.ManyToManyField('Tag', blank=True)"


def test_one_to_one_placement():
    # Each Passport has exactly one Person; a Person may have no Passport -> field on Passport.
    app = build(cls('Person'), cls('Passport'),
                associations=[assoc('a', end('Person', 'holder'), end('Passport', 'passport', 0, 1))])
    assert definition(app, 'Passport', 'holder') == \
        "models.OneToOneField('Person', on_delete=models.PROTECT, related_name='passport')"
    # Otherwise, on the source.
    app = build(cls('User'), cls('Profile'),
                associations=[assoc('a', end('User', 'user'), end('Profile', 'profile'))])
    assert definition(app, 'User', 'profile') == \
        "models.OneToOneField('Profile', on_delete=models.PROTECT, related_name='user')"


def test_self_association():
    app = build(cls('Employee'), associations=[
        assoc('a', end('Employee', 'reports', 0, MANY), end('Employee', 'manager', 0, 1)),
        assoc('b', end('Employee', 'friends', 0, MANY), end('Employee', 'friends_of', 0, MANY))])
    assert definition(app, 'Employee', 'manager') == \
        "models.ForeignKey('self', on_delete=models.SET_NULL, null=True, blank=True, related_name='reports')"
    assert definition(app, 'Employee', 'friends_of') == "models.ManyToManyField('self', blank=True)"


def test_association_tagged_values():
    app = build(cls('A'), cls('B'), associations=[
        assoc('x', end('A', upper=MANY), end('B', 'b', tagged_values=None), tagged_values=None)])
    assert field(app, 'A', 'b').options['on_delete'] == 'models.PROTECT'
    app = build(cls('A'), cls('B'), associations=[
        assoc('x', end('A', upper=MANY), end('B', 'b', tagged_values=tags(on_delete='cascade', verbose_name='Bee')))])
    assert definition(app, 'A', 'b') == \
        "models.ForeignKey('B', on_delete=models.CASCADE, verbose_name='Bee')"


def test_reverse_accessor_clashes_are_resolved():
    app = build(cls('User'), cls('Message'), associations=[
        assoc('a', end('Message', upper=MANY), end('User', 'sender')),
        assoc('b', end('Message', upper=MANY), end('User', 'recipient'))])
    assert field(app, 'Message', 'sender').options['related_name'] == "'message_senders'"
    assert field(app, 'Message', 'recipient').options['related_name'] == "'message_recipients'"


def test_related_name_clashing_with_a_field():
    app = build(cls('Team', attr('members')), cls('Player'), associations=[
        assoc('a', end('Player', 'members', 0, MANY), end('Team', 'team'))])
    assert field(app, 'Player', 'team').options['related_name'] == "'player_teams'"


def test_relation_field_name_clashing_with_attribute():
    app = build(cls('Order', attr('customer')), cls('Customer'), associations=[
        assoc('a', end('Order', upper=MANY), end('Customer', 'customer'))])
    assert [f.name for f in model(app, 'Order').fields] == ['customer', 'customer_2']


# --------------------------------------------------------------- inheritance
def test_inheritance_and_abstract_classes():
    app = build(cls('Base', attr('created', 'DateTime'), is_abstract=True), cls('Animal', attr('name')),
                cls('Dog', attr('breed')),
                generalizations=[Generalization('g1', 'Base', 'Animal'), Generalization('g2', 'Animal', 'Dog')])
    base, animal, dog = (model(app, n) for n in ('Base', 'Animal', 'Dog'))
    assert base.is_abstract and ('abstract', 'True') in base.meta
    assert animal.bases == 'Base' and dog.bases == 'Animal'
    assert [f.name for f in dog.all_fields] == ['created', 'name', 'breed']
    # The abstract base has no text field: generic __str__, overridden by Animal and inherited by Dog.
    assert base.str_body == "'%s #%s' % (type(self).__name__, self.pk)"
    assert animal.str_body == 'str(self.name)' and dog.str_body is None
    assert [m.name for m in app.concrete_models] == ['Animal', 'Dog']


def test_abstract_class_referenced_by_a_relationship_is_concrete():
    app = build(cls('Party', is_abstract=True), cls('Contract'), associations=[
        assoc('a', end('Contract', upper=MANY), end('Party', 'party'))])
    assert not model(app, 'Party').is_abstract
    assert any('Party' in w and 'concrete' in w for w in app.warnings)


def test_related_names_in_abstract_models_are_unique_per_class():
    app = build(cls('Owned', is_abstract=True), cls('Car'), cls('House'), cls('Person'),
                generalizations=[Generalization('g1', 'Owned', 'Car'), Generalization('g2', 'Owned', 'House')],
                associations=[assoc('a', end('Owned', 'things', 0, MANY), end('Person', 'owner'))])
    assert field(app, 'Owned', 'owner').options['related_name'] == "'%(class)s_things'"


def test_redefined_inherited_attribute_is_skipped():
    app = build(cls('A', attr('name')), cls('B', attr('name'), attr('extra')),
                generalizations=[Generalization('g', 'A', 'B')])
    assert [f.name for f in model(app, 'B').fields] == ['extra']


# ---------------------------------------------------------------- Meta/names
def test_meta_options():
    app = build(cls('Item', attr('title'), attr('createdAt', 'DateTime'), tags={
        'tablename': 'items', 'title': 'Catalogue item', 'verbose_name_plural': 'catalogue',
        'ordering': '-createdAt, title, unknown'}))
    assert model(app, 'Item').meta == [('db_table', "'items'"), ('ordering', "['-created_at', 'title']"),
                                       ('verbose_name', "'Catalogue item'"),
                                       ('verbose_name_plural', "'catalogue'")]
    assert any('unknown' in w for w in app.warnings)


def test_class_names_are_sanitized_and_unique():
    app = build(cls('order item'), Classe_with_id('Dup1', 'Dup'), Classe_with_id('Dup2', 'Dup'))
    assert [m.name for m in app.models] == ['OrderItem', 'Dup', 'Dup2']


def Classe_with_id(id, name):
    from uml2fmw.models import Classe
    return Classe(id, name)


def test_view_models_follow_view_class_stereotype():
    app = build(cls('A'), cls('B', stereotypes=['view_class']))
    assert [m.name for m in app.view_models] == ['B']
    app = build(cls('A'), cls('B'))
    assert [m.name for m in app.view_models] == ['A', 'B']


def test_long_definitions_are_wrapped():
    app = build(cls('Thing', attr('value', tags={'verbose_name': 'A very long verbose name for this field',
                                                 'help_text': 'And an equally long help text to go with it'})))
    source = field(app, 'Thing', 'value').source
    assert source.splitlines()[0] == 'value = models.CharField('
    assert source.splitlines()[-1] == '    )'


def test_example_models():
    app = DjangoApp(load_project(LIBRARY_XMI))
    assert app.warnings == []
    assert definition(app, 'Copy', 'book') == \
        "models.ForeignKey('Book', on_delete=models.CASCADE, related_name='copies')"
    assert definition(app, 'Member', 'favorite_book') == \
        "models.ForeignKey('Book', on_delete=models.SET_NULL, null=True, blank=True)"
    app = DjangoApp(load_project(EA_XMI))
    assert definition(app, 'Product', 'price') == \
        "models.DecimalField(max_digits=8, decimal_places=2, help_text='Unit price, taxes included.')"
    assert [m.name for m in app.view_models] == ['Product', 'Order']


def test_edge_cases_model():
    app = DjangoApp(load_project(EDGE_XMI))
    assert [m.name for m in app.models] == ['EnderecoDeEntrega', 'Item', 'item2', 'Models', 'Decimal', 'Customer',
                                            'Order', 'Rating']
    assert [c.name for c in app.choices] == ['ModelsChoices']
    assert [f.name for f in model(app, 'EnderecoDeEntrega').fields] == [
        'class_field', 'pk_field', 'check_field', 'save_field', 'objects_field', 'e_mail', 'kind']
    # 'customer_id' is the column of the 'customer' foreign key.
    assert [f.name for f in model(app, 'Order').fields] == ['from_field', 'item', 'item_2', 'customer']
    assert field(app, 'Order', 'from_field').options['related_name'] == "'class_field'"
    # Association class: a model with a foreign key to each participant.
    assert [f.definition for f in model(app, 'Rating').fields] == [
        'models.IntegerField()', "models.ForeignKey('Customer', on_delete=models.PROTECT)",
        "models.ForeignKey('Item', on_delete=models.PROTECT)"]
    assert definition(app, 'Customer', 'friends') == "models.ManyToManyField('self', blank=True)"
