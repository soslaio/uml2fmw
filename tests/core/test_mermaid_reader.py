# -*- coding: utf-8 -*-
"""Reader of Markdown files with Mermaid class diagrams (uml2fmw.readers.mermaid)."""

import logging
import os
import textwrap

import pytest

from support import EXAMPLES, EXAMPLES_DIR, LIBRARY_XMI, VP_XML, build_examples_module
from uml2fmw.generator import Generator
from uml2fmw.models import MANY, Project
from uml2fmw.readers import MermaidError, UnsupportedFormatError, load_project, mermaid
from uml2fmw.targets.django.context import DjangoApp


def fenced(body, info='mermaid', fence='```'):
    return '%s%s\n%s\n%s\n' % (fence, info, textwrap.dedent(body).strip('\n'), fence)


def diagram(body):
    return fenced('classDiagram\n' + textwrap.dedent(body).strip('\n'))


def block(body):
    return fenced(body, info='yaml uml2fmw')


def read(text, **kwargs):
    return mermaid.read(text, **kwargs)


def app(text, **kwargs):
    return DjangoApp(read(text, **kwargs))


def field(django_app, model_name, field_name):
    model = next(m for m in django_app.models if m.name == model_name)
    return next(f for f in model.fields if f.name == field_name)


# ------------------------------------------------------------------ scanning
@pytest.mark.parametrize('opening, closing', [('```', '```'), ('~~~', '~~~'), ('````', '````'), ('   ```', '```')])
def test_fence_variants(opening, closing):
    text = '%smermaid\nclassDiagram\n    class A\n%s\n' % (opening, closing)
    assert [c for c in read(text).classes] and read(text).classes['A'].name == 'A'


def test_fence_info_string_may_have_more_words():
    assert 'A' in read('```mermaid {theme=dark}\nclassDiagram\n  class A\n```\n').classes


def test_longer_closing_fence_is_needed_to_close_a_longer_opening_fence():
    text = '````mermaid\nclassDiagram\n  class A\n```\n  class B\n````\nafter\n'
    blocks, _ = mermaid.blocks_of(text)
    # The three backticks do not close a four-backtick fence.
    assert len(blocks) == 1 and [t for _, t in blocks[0].lines][-2:] == ['```', '  class B']


def test_other_diagrams_and_code_blocks_are_ignored():
    text = ('```python\nclassDiagram\n```\n' + fenced('flowchart TD\n  A --> B') +
            fenced('sequenceDiagram\n  A->>B: hi') + diagram('class Book'))
    assert list(read(text).classes.keys()) == ['Book']


def test_class_diagram_after_front_matter_and_comments():
    text = fenced('---\ntitle: Shop\n---\n%% a comment\n\nclassDiagram-v2\n  class Item')
    project = read(text)
    assert project.name == 'Shop' and list(project.classes.keys()) == ['Item']


def test_file_without_class_diagram():
    with pytest.raises(MermaidError, match='no Mermaid class diagram.*Supported model formats'):
        read('# Title\n\nSome text.\n' + fenced('flowchart TD\n  A --> B'))


def test_metadata_block_before_any_diagram_is_an_error():
    with pytest.raises(MermaidError, match='line 1: the "yaml uml2fmw" block comes before any Mermaid class diagram'):
        read(block('roles: [admin]') + diagram('class A'))


def test_two_metadata_blocks_for_one_diagram_are_an_error():
    text = diagram('class A') + block('roles: [admin]') + block('roles: [admin]')
    with pytest.raises(MermaidError, match='already has a "yaml uml2fmw" block'):
        read(text)


def test_metadata_info_string_is_case_insensitive_and_other_yaml_blocks_are_not_metadata():
    text = (diagram('class A') + fenced('roles: [x]', info='yaml') +
            fenced('roles: [admin, viewer]', info='YAML uml2fmw'))
    assert read(text).tagged_values.value('roles') == 'admin, viewer'


# ------------------------------------------------------- classes and attributes
def test_classes_attributes_and_enumeration():
    project = read(diagram('''
        class Status {
            <<enumeration>>
            draft
            +published
            on loan
        }
        class Book {
            +String title
            -int pages
            #Status status
            ~Date released
        }
    '''))
    assert [lit.name for lit in project.enumerations['Status'].literals] == ['draft', 'published', 'on loan']
    book = project.classes['Book']
    assert [(a.name, a.attr_type) for a in book.attributes] == [
        ('title', 'String'), ('pages', 'int'), ('status', 'Status'), ('released', 'Date')]
    status = book.attributes['status']
    assert (status.type_kind, status.type_id) == ('enumeration', 'Status')
    assert 'Status' not in project.classes


def test_enum_annotation_alias():
    project = read(diagram('class Color {\n  <<enum>>\n  red\n}'))
    assert list(project.enumerations.keys()) == ['Color']


def test_datatype_annotation_types_attributes_stored_as_structured_data():
    project = read(diagram('class Address {\n  <<datatype>>\n  +String street\n}\nclass Shop {\n  +Address address\n}'))
    assert list(project.classes.keys()) == ['Shop'] and not list(project.associations)
    address = project.classes['Shop'].attributes['address']
    assert (address.type_kind, address.type_id) == ('datatype', 'Address')
    assert 'JSONField' in field(DjangoApp(project), 'Shop', 'address').definition


def test_one_line_members():
    project = read(diagram('class Book\nBook : +int pages\nBook : +String title'))
    assert [a.name for a in project.classes['Book'].attributes] == ['pages', 'title']


def test_abstract_class_in_body_and_in_line_form():
    project = read(diagram('class A {\n  <<abstract>>\n}\nclass B\n<<abstract>> B\nclass C'))
    assert [c.is_abstract for c in project.classes] == [True, True, False]


def test_attribute_multiplicity_and_static_marker():
    project = read(diagram('class P {\n  +Date birthDate [0..1]\n  +String tags [*]\n  +int count$\n}'))
    attributes = project.classes['P'].attributes
    assert (attributes['birthDate'].lower, attributes['birthDate'].upper) == (0, 1)
    assert (attributes['tags'].lower, attributes['tags'].upper) == (0, MANY)
    assert attributes['count'].is_static and not attributes['tags'].is_static


def test_other_annotations_are_stereotypes():
    project = read(diagram('''
        class A {
            <<view_class>>
            +String name
        }
        class B
        <<view_class>> B
        <<service>> B
        class C
    '''))
    by_name = {c.name: c for c in project.classes}
    assert [by_name[n].stereotypes.names for n in 'ABC'] == [['view_class'], ['view_class', 'service'], []]
    assert [by_name[n].is_view_class for n in 'ABC'] == [True, True, False]


def test_labels_and_css_suffixes_keep_the_class_name():
    project = read(diagram('class A["The A"]\nclass B:::highlight\nclass C["Label"]:::x {\n  +int n\n}'))
    assert list(project.classes.keys()) == ['A', 'B', 'C']
    assert [a.name for a in project.classes['C'].attributes] == ['n']


def test_attribute_typed_by_a_class_becomes_an_association():
    project = read(diagram('class Book {\n  +Author author [0..1]\n}\nclass Author'))
    association = next(iter(project.associations))
    assert association.implicit and (association.from_id, association.to_id) == ('Book', 'Author')
    assert association.target.lower == 0 and association.target.name == 'author'


def test_class_note_is_documentation():
    project = read(diagram('class Book\nnote for Book "A published work.\\nSecond line."\nnote "General note"'))
    assert project.classes['Book'].documentation == 'A published work.\nSecond line.'


# --------------------------------------------------------------- relationships
def relationship(text):
    project = read(diagram(text))
    return project, next(iter(project.associations))


def test_association_with_multiplicities_and_role():
    _, assoc = relationship('Author "1" --> "*" Book : books')
    assert (assoc.from_id, assoc.to_id) == ('Author', 'Book')
    assert (assoc.source.lower, assoc.source.upper) == (1, 1)
    assert (assoc.target.lower, assoc.target.upper) == (0, MANY)
    assert assoc.target.name == 'books' and assoc.source.name == ''


def test_arrow_written_the_other_way_is_the_same_association():
    _, forward = relationship('Author "1" --> "*" Book : books')
    _, backward = relationship('Book "*" <-- "1" Author : books')
    key = lambda a: (a.from_id, a.to_id, a.source.multiplicity, a.target.multiplicity, a.target.name)  # noqa: E731
    assert key(forward) == key(backward)


@pytest.mark.parametrize('arrow', ['--', '<-->'])
def test_undirected_and_bidirectional_follow_the_written_order(arrow):
    _, assoc = relationship('A "1" %s "*" B' % arrow)
    assert (assoc.from_id, assoc.to_id) == ('A', 'B')


def test_composition_and_aggregation():
    project = read(diagram('Order "1" *-- "*" Line\nLine --* Whole\nTeam o-- Player\nPart --o Team'))
    order_line, line_whole, team_player, part_team = list(project.associations)
    assert order_line.target.is_composite and not order_line.source.is_composite
    assert (line_whole.from_id, line_whole.to_id) == ('Line', 'Whole') and line_whole.source.is_composite
    assert team_player.target.aggregation == 'shared' and part_team.source.aggregation == 'shared'
    assert not team_player.target.is_composite


@pytest.mark.parametrize('text, parent, child', [('Person <|-- Employee', 'Person', 'Employee'),
                                                 ('Employee --|> Person', 'Person', 'Employee')])
def test_inheritance(text, parent, child):
    project = read(diagram(text))
    assert [c.name for c in project.classes[child].parents] == [parent]


def test_default_multiplicity_is_one_to_one():
    _, assoc = relationship('A --> B')
    assert (assoc.source.multiplicity, assoc.target.multiplicity) == ('1', '1')


@pytest.mark.parametrize('text, expected', [
    ('many', '0..*'), ('n', '0..*'), ('0..n', '0..*'), ('1..n', '1..*'), ('1..*', '1..*'), ('0..1', '0..1'),
    ('*', '0..*'), ('2..5', '2..5'), ('3', '3')])
def test_multiplicity_forms(text, expected):
    _, assoc = relationship('A "1" --> "%s" B' % text)
    assert assoc.target.multiplicity == expected


def test_invalid_multiplicity_names_the_line():
    with pytest.raises(MermaidError, match='line 5: invalid multiplicity "several"'):
        read(diagram('class A\n\nA "1" --> "several" B'))


def test_class_known_only_from_a_relationship_is_created():
    project, _ = relationship('Author --> Book')
    assert sorted(project.classes.keys()) == ['Author', 'Book'] and not list(project.classes['Book'].attributes)


# ------------------------------------------------- ignored and unsupported syntax
def test_presentation_syntax_is_ignored():
    plain = read(diagram('class Book {\n  +String title\n}'))
    styled = read(diagram('''
        direction LR
        classDef important fill:#f96
        class Book:::important {
            +String title
        }
        style Book fill:#f9f
        cssClass "Book" important
        click Book href "https://example.com"
        link Book "https://example.com"
        callback Book "handler"
        accTitle: Title
        accDescr {
            A description
            on two lines
        }
        note "A general note"
        %% a comment
    '''))
    assert ([c.name for c in styled.classes], [a.name for a in styled.classes['Book'].attributes]) == (
        [c.name for c in plain.classes], ['title'])


@pytest.mark.parametrize('line', ['Order ..> Clock', 'Shape <|.. Circle', 'A .. B', 'Shape ..|> Drawable'])
def test_dotted_relations_are_ignored_with_a_warning(line, caplog):
    with caplog.at_level(logging.WARNING):
        project = read(diagram(line))
    assert not list(project.associations) and not list(project.generalizations)
    assert 'line 3: ignored' in caplog.text


@pytest.mark.parametrize('body, message', [
    ('class A {\n  +setTags(Map~String,Integer~ tags)\n}', r'line 4: generics'),
    ('class A {\n  +save(\n}', r'line 4: not a method: "\+save\("'),
    ('class A {\n  +add(Type a b)\n}', r'line 4: invalid parameter "Type a b"'),
    ('class A {\n  +add(Type a,)\n}', r'line 4: invalid parameter ""'),
    ('class A {\n  +String(50) title\n}', r'line 4: .*max_length'),
    ('class A {\n  +Numeric(10, 2) price\n}', r'line 4: .*max_digits'),
    ('class A {\n  +Map~String,int~ values\n}', r'line 4: generics'),
    ('class Square~Shape~', r'line 3: generic classes'),
    ('namespace Sales {\n  class A\n}', r'line 3: namespaces are not supported'),
    ('class A {\n  title\n}', r'line 4: attribute "title" has no type; write it as "Type title"'),
    ('class A {\n  +title : String = 1\n}', r'line 4: not an attribute'),
    ('class A\nthis is not mermaid', r'line 4: not recognized: "this is not mermaid"'),
    ('class Status {\n  <<enumeration>>\n  draft()\n}', r'line 5: "draft\(\)" is not a literal'),
    ('class Status {\n  <<enumeration>>\n  a\n}\nclass B\nStatus --> B', r'line 8: Status is an enumeration or a data'),
    ('class P {\n  <<datatype>>\n}\nclass B\nB <|-- P', r'line 7: only classes can take part in a generalization'),
])
def test_unsupported_syntax_is_an_error_naming_the_line(body, message):
    with pytest.raises(MermaidError, match=message):
        read(diagram(body))


def test_error_names_the_file(tmp_path):
    path = tmp_path / 'model.md'
    path.write_text(diagram('class A {\n  title\n}'))
    with pytest.raises(MermaidError, match='"model.md", line 4'):
        mermaid.read(path.read_text(), str(path))


def test_line_numbers_count_lines_of_the_markdown_file():
    text = '# Title\n\nSome prose.\n\n' + diagram('class A\n+oops')
    with pytest.raises(MermaidError, match='line 8'):
        read(text)


# ------------------------------------------------------------- metadata block
def test_tagged_values_change_the_schema_like_xmi_ones():
    text = diagram('class Book {\n  +String isbn\n  +String title\n  +String note\n}') + block('''
        classes:
          Book:
            db_table: books
            attributes:
              isbn: {primary_key: true}
              title: {max_length: 200, unique: true}
    ''')
    django = app(text)
    assert 'max_length=200' in field(django, 'Book', 'title').definition
    assert 'unique=True' in field(django, 'Book', 'title').definition
    assert 'primary_key=True' in field(django, 'Book', 'isbn').definition
    model = next(m for m in django.models if m.name == 'Book')
    assert ('db_table', "'books'") in model.meta


def test_default_value_tagged_value():
    text = diagram('''
        class Book {
            +Status status
        }
        class Status {
            <<enumeration>>
            draft
            final
        }
    ''') + block('classes: {Book: {attributes: {status: {default: final}}}}')
    assert 'Status.FINAL' in field(app(text), 'Book', 'status').definition


def test_roles_and_permissions_at_model_level():
    project = read(diagram('class A') + block('''
        roles: [admin, librarian, reader]
        view_roles: [reader, librarian]
        delete_roles: admin
        author: A. Writer
    '''))
    assert project.tagged_values.value('roles') == 'admin, librarian, reader'
    assert project.tagged_values.value('view_roles') == 'reader, librarian'
    assert project.tagged_values.value('delete_roles') == 'admin'
    assert project.author == 'A. Writer'


def test_stereotypes_in_the_block():
    project = read(diagram('class A\nclass B') + block('classes: {A: {stereotypes: [view_class]}}'))
    assert {c.name: c.is_view_class for c in project.classes} == {'A': True, 'B': False}


def test_documentation_in_the_block_wins_over_notes_and_becomes_help_text():
    text = diagram('class Book {\n  +String isbn\n}\nnote for Book "From the note"') + block('''
        documentation: The whole model.
        classes:
          Book:
            documentation: From the block
            attributes:
              isbn: {documentation: International number}
    ''')
    project = read(text)
    assert project.documentation == 'The whole model.'
    assert project.classes['Book'].documentation == 'From the block'
    assert "help_text='International number'" in field(app(text), 'Book', 'isbn').definition


def test_enumeration_documentation_in_the_block():
    project = read(diagram('class S {\n  <<enumeration>>\n  a\n}') + block('classes: {S: {documentation: States}}'))
    assert project.enumerations['S'].documentation == 'States'


def test_values_are_converted_to_text():
    project = read(diagram('class A {\n  +int n\n}') + block('''
        classes:
          A:
            ordering: [-n, id]
            attributes:
              n: {null: true, unique: false, max_digits: 5, default: 1.5}
    '''))
    values = {t.name: t.value for t in project.classes['A'].attributes['n'].tagged_values}
    assert values == {'null': 'true', 'unique': 'false', 'max_digits': '5', 'default': '1.5'}
    assert project.classes['A'].tagged_values.value('ordering') == '-n, id'


@pytest.mark.parametrize('data, message', [
    ('classes: {Ghost: {db_table: x}}', 'line 5: the block describes the class "Ghost", which is not in the diagram'),
    ('classes: {A: {attributes: {nope: {unique: true}}}}', 'the attribute "A.nope", which is not in the diagram'),
    ('associations: {"A.rel": {inverse: x}}', 'the association "A.rel", which is not in the diagram'),
    ('rolls: [admin]', 'unknown key "rolls"'),
    ('- a\n- b', 'must be a mapping'),
    ('classes: [A]', '"classes" in the block must be a mapping'),
    ('classes: {A: {stereotypes: view_class}}', '"stereotypes" in class A must be a list'),
    ('roles: [admin\nclasses: {}', 'is not valid YAML'),
])
def test_invalid_metadata_is_an_error(data, message):
    with pytest.raises(MermaidError, match=message):
        read(diagram('class A') + block(data))


def test_yaml_error_names_the_markdown_line():
    text = diagram('class A') + block('roles: [admin\nclasses: {}')
    with pytest.raises(MermaidError, match=r'line \d+: the "yaml uml2fmw" block is not valid YAML'):
        read(text)


def test_empty_block_is_accepted():
    assert list(read(diagram('class A') + block('# nothing here')).classes.keys()) == ['A']


# --------------------------------------------------------- association metadata
ASSOCIATIONS = diagram('Author "1" --> "*" Book : books\nOrder --> Customer')


def test_inverse_and_tagged_values_of_an_association():
    text = ASSOCIATIONS + block('''
        associations:
          Author.books: {inverse: author, on_delete: CASCADE, documentation: Written by, stereotypes: [owned]}
    ''')
    assoc = next(a for a in read(text).associations if a.target.name == 'books')
    assert assoc.source.name == 'author'
    assert assoc.tagged_values.value('on_delete') == 'CASCADE'
    assert assoc.documentation == 'Written by' and assoc.stereotypes.names == ['owned']
    book = field(app(text), 'Book', 'author')
    assert 'on_delete=models.CASCADE' in book.definition and "related_name='books'" in book.definition


def test_unlabeled_association_is_addressed_with_the_classes():
    text = ASSOCIATIONS + block('associations: {"Order->Customer": {inverse: orders}}')
    assert next(a for a in read(text).associations if a.from_id == 'Order').source.name == 'orders'


def test_ambiguous_association_asks_for_labels():
    text = diagram('Order --> Customer\nOrder --> Customer') + block('associations: {"Order->Customer": {inverse: x}}')
    with pytest.raises(MermaidError, match='matches 2 associations.*give them labels'):
        read(text)


def test_description_of_an_attribute_typed_by_a_class_goes_through_the_attribute():
    text = diagram('class Book {\n  +Author author\n}\nclass Author') + block(
        'classes: {Book: {attributes: {author: {on_delete: CASCADE}}}}')
    assoc = next(iter(read(text).associations))
    assert assoc.target.tagged_values.value('on_delete') == 'CASCADE'


# ----------------------------------------------------------------- project name
def test_project_name_precedence(tmp_path):
    titled = fenced('---\ntitle: Titled\n---\nclassDiagram\n  class A')
    assert read('# Heading\n\n' + titled + block('project: Named'), path=str(tmp_path / 'f.md')).name == 'Named'
    assert read('# Heading\n\n' + titled, path=str(tmp_path / 'f.md')).name == 'Titled'
    assert read('Intro\n\n# Library\n\n' + diagram('class A'), path=str(tmp_path / 'f.md')).name == 'Library'
    assert read('## Not level one\n\n' + diagram('class A'), path=str(tmp_path / 'shop_model.md')).name == 'shop_model'
    assert read(diagram('class A')).name == 'project'


def test_heading_inside_a_code_block_is_not_the_heading():
    assert read(fenced('# a comment', info='python') + '# Real\n' + diagram('class A')).name == 'Real'


def test_source_format():
    assert read(diagram('class A')).source_format == 'Mermaid class diagram'


# ----------------------------------------------------------- several diagrams
SEVERAL = (fenced('---\ntitle: Catalog\n---\nclassDiagram\n  class Book') + block('roles: [catalog_admin]') +
           'text\n' + fenced('flowchart TD\n  A --> B') +
           fenced('---\ntitle: Loans\n---\nclassDiagram\n  class Loan') + block('roles: [lender]') +
           diagram('class Third'))


def test_several_diagrams_need_a_choice_and_list_the_candidates():
    with pytest.raises(MermaidError) as error:
        read(SEVERAL)
    message = str(error.value)
    assert '3 class diagrams' in message and '--diagram' in message
    assert '1. Catalog (line 1)' in message and '2. Loans (line 16)' in message and '3. (untitled) (line 26)' in message


@pytest.mark.parametrize('choice, expected', [('1', 'Book'), ('2', 'Loan'), (2, 'Loan'), ('3', 'Third'),
                                              ('Loans', 'Loan'), ('loans', 'Loan'), (' Catalog ', 'Book')])
def test_choice_by_position_or_title(choice, expected):
    assert list(read(SEVERAL, diagram=choice).classes.keys()) == [expected]


def test_each_diagram_has_its_own_metadata_block():
    assert read(SEVERAL, diagram='1').tagged_values.value('roles') == 'catalog_admin'
    assert read(SEVERAL, diagram='2').tagged_values.value('roles') == 'lender'
    assert read(SEVERAL, diagram='3').tagged_values.value('roles') is None


@pytest.mark.parametrize('choice', ['0', '4', 'Nope'])
def test_unknown_diagram_lists_the_available_ones(choice):
    with pytest.raises(MermaidError, match='(?s)no class diagram "%s".*1\\. Catalog' % choice):
        read(SEVERAL, diagram=choice)


def test_duplicate_titles_need_a_position():
    text = fenced('---\ntitle: Same\n---\nclassDiagram\n  class A') * 2
    with pytest.raises(MermaidError, match='2 diagrams .* are titled "Same"'):
        read(text, diagram='Same')


def test_single_diagram_needs_no_choice_but_a_wrong_one_is_an_error():
    text = fenced('flowchart TD\n  A --> B') + diagram('class A')
    assert list(read(text).classes.keys()) == ['A']
    assert list(read(text, diagram='1').classes.keys()) == ['A']
    with pytest.raises(MermaidError, match='no class diagram "2"'):
        read(text, diagram='2')


# ----------------------------------------------------- detection and the API
def test_markdown_is_detected_by_content_not_extension(tmp_path):
    text = '# Shop\n\n' + diagram('class Item {\n  +String name\n}')
    for name in ('model.md', 'model.txt', 'model'):
        path = tmp_path / name
        path.write_text(text, encoding='utf-8')
        assert list(load_project(str(path)).classes.keys()) == ['Item']


@pytest.mark.parametrize('start', ['<!-- generated -->\n', '<p align="center"><img src="logo.png"></p>\n\n',
                                   '﻿', '\n\n   \n'])
def test_markdown_starting_with_html_or_a_bom_is_not_read_as_xml(tmp_path, start):
    path = tmp_path / 'README.md'
    path.write_text(start + '# Shop\n' + diagram('class Item'), encoding='utf-8')
    assert load_project(str(path)).name == 'Shop'


def test_text_that_is_neither_xml_nor_markdown_with_a_diagram_lists_the_formats(tmp_path):
    path = tmp_path / 'notes.txt'
    path.write_text('just some notes\n', encoding='utf-8')
    with pytest.raises(MermaidError, match='no Mermaid class diagram.*XMI 2.x, Visual Paradigm XML and Markdown'):
        load_project(str(path))


def test_binary_file_is_reported(tmp_path):
    path = tmp_path / 'model.bin'
    path.write_bytes(b'\xff\xfe\x00\x01 not text')
    with pytest.raises(UnsupportedFormatError, match='not a UTF-8 text file'):
        load_project(str(path))


def test_xml_files_are_read_as_before_and_reject_the_diagram_option():
    assert load_project(LIBRARY_XMI).source_format == 'XMI 2.x'
    assert load_project(LIBRARY_XMI, diagram=None).source_format == 'XMI 2.x'
    with pytest.raises(UnsupportedFormatError, match='--diagram option only applies to Markdown.*read as XMI 2.x'):
        load_project(LIBRARY_XMI, diagram='1')
    with pytest.raises(UnsupportedFormatError, match='read as Visual Paradigm XML'):
        load_project(VP_XML, diagram='Loans')


def test_diagram_choice_through_project_and_generator(tmp_path):
    path = tmp_path / 'two.md'
    path.write_text(SEVERAL, encoding='utf-8')
    assert list(Project.from_file(str(path), diagram='Loans').classes.keys()) == ['Loan']
    generator = Generator(str(path), framework='django', output_dir=str(tmp_path / 'out'), diagram='2')
    assert generator.diagram == '2' and list(generator.project.classes.keys()) == ['Loan']
    with pytest.raises(MermaidError, match='2 class diagrams|3 class diagrams'):
        Generator(str(path), framework='django', output_dir=str(tmp_path / 'out'))
    with pytest.raises(UnsupportedFormatError, match='--diagram'):
        Generator(LIBRARY_XMI, framework='django', output_dir=str(tmp_path / 'out'), diagram='1')


# --------------------------------------------------- round trip of the examples
def signature(project):
    """What the generators decide from a project: the Django models, their fields, options and the access rules."""
    django = DjangoApp(project)
    models = [(m.name, m.bases, [(f.name, f.definition) for f in m.fields], list(m.meta)) for m in django.models]
    return {'models': sorted(models), 'roles': django.roles_source, 'permissions': django.permissions_source}


@pytest.mark.parametrize('example', EXAMPLES)
def test_every_example_survives_a_round_trip_through_markdown(tmp_path, example):
    original = load_project(os.path.join(EXAMPLES_DIR, example))
    path = tmp_path / 'model.md'
    path.write_text(build_examples_module().markdown_model(original), encoding='utf-8')
    again = load_project(str(path))
    assert again.name == original.name
    assert signature(again) == signature(original)


@pytest.mark.parametrize('framework', ['django', 'fastapi'])
@pytest.mark.parametrize('example', EXAMPLES)
def test_generated_applications_are_the_same_after_a_round_trip(tmp_path, monkeypatch, example, framework):
    monkeypatch.setattr('secrets.token_urlsafe', lambda *args: 'fixed-secret')
    path = tmp_path / 'model.md'
    path.write_text(build_examples_module().markdown_model(load_project(os.path.join(EXAMPLES_DIR, example))),
                    encoding='utf-8')

    def generate(model, folder):
        generator = Generator(model, framework=framework, output_dir=str(tmp_path / folder), frontend='none')
        return {os.path.relpath(p, str(tmp_path / folder)): code for p, code in generator.generate().items()}

    original = generate(os.path.join(EXAMPLES_DIR, example), 'original')
    again = generate(str(path), 'again')
    assert sorted(again) == sorted(original)
    # Only the README names the format the model was read from.
    assert sorted(p for p in original if original[p] != again[p] and not p.endswith('README.md')) == []


def test_uml_notation_name_colon_type_is_read_like_type_name():
    project = read(diagram('''
        class Usuario {
            -id: Long
            -nome: String
            +dataCriacao : DateTime
            +tags: List~String~
            +apelido: String [0..1]
            +cadastrar(termo: String, traducao: String) Palavra
            +listar() : List~Palavra~
            +remover(palavraId: Long) void
        }
        class Palavra
    '''))
    classe = project.classes.find('name', 'Usuario')
    attributes = dict((a.name, a) for a in classe.attributes)
    found = [(a.name, a.attr_type) for a in classe.attributes]
    assert found[:3] == [('id', 'Long'), ('nome', 'String'), ('dataCriacao', 'DateTime')]
    assert attributes['tags'].upper == MANY and attributes['apelido'].lower == 0
    operations = dict((o.name, o) for o in classe.operations)
    parameters = [(p.name, p.attr_type) for p in operations['cadastrar'].parameters]
    assert parameters == [('termo', 'String'), ('traducao', 'String')]
    assert operations['cadastrar'].return_type.attr_type == 'Palavra'
    assert operations['listar'].return_type.attr_type == 'Palavra' and operations['listar'].return_type.upper == MANY
    assert [(p.name, p.attr_type) for p in operations['remover'].parameters] == [('palavraId', 'Long')]


def test_namespaced_types_are_not_mistaken_for_uml_notation():
    classe = read(diagram('class A {\n a::B thing\n }')).classes.find('name', 'A')
    assert [(a.name, a.attr_type) for a in classe.attributes] == [('thing', 'a::B')]
