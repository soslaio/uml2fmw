# -*- coding: utf-8 -*-
"""The initial migration of a generated Django project."""

import ast
import os

import pytest

from support import LIBRARY_XMI, MIGRATIONS_MD, all_files, generate_codes


def migration_of(model, tmp_path, name='migration'):
    generator, codes = generate_codes(model, 'django', tmp_path / name)
    path = os.path.join(generator.destination, generator.project.package, 'migrations', '0001_initial.py')
    return codes.get(path), generator


def operations_of(source):
    """[(operation, model name, field names)] of the operations of a migration, from its syntax tree."""
    tree = ast.parse(source)
    assignment = next(n for n in ast.walk(tree) if isinstance(n, ast.Assign) and n.targets[0].id == 'operations')
    result = []
    for call in assignment.value.elts:
        keywords = dict((k.arg, k.value) for k in call.keywords)
        names = [ast.literal_eval(e.elts[0]) for e in keywords['fields'].elts] if 'fields' in keywords \
            else [ast.literal_eval(keywords['name'])]
        model = ast.literal_eval(keywords['name'] if call.func.attr == 'CreateModel' else keywords['model_name'])
        result.append((call.func.attr, model, names, keywords))
    return result


@pytest.fixture(scope='module')
def hard(tmp_path_factory):
    source, generator = migration_of(MIGRATIONS_MD, tmp_path_factory.mktemp('hard'))
    return source, operations_of(source)


def test_migration_is_generated_and_compiles(hard):
    source, operations = hard
    compile(source, '0001_initial.py', 'exec')
    assert 'initial = True' in source and 'dependencies = []' in source
    assert [o[0] for o in operations] == ['CreateModel'] * 9 + ['AddField'] * 12 or \
        {o[0] for o in operations} == {'CreateModel', 'AddField'}


def test_models_are_created_with_their_parents_first_and_relationships_afterwards(hard):
    _, operations = hard
    created = [o[1] for o in operations if o[0] == 'CreateModel']
    assert created.index('Person') < created.index('Employee') < created.index('Manager')
    assert created.index('Person') < created.index('Customer')
    assert 'Auditable' not in created and 'Stamped' not in created  # abstract classes have no table
    first_add = next(i for i, o in enumerate(operations) if o[0] == 'AddField')
    assert all(o[0] == 'AddField' for o in operations[first_add:])
    added = {(o[1].lower(), o[2][0]) for o in operations if o[0] == 'AddField'}
    assert {('employee', 'boss'), ('task', 'related'), ('task', 'tags'), ('team', 'department'),
            ('department', 'team'), ('account', 'profile'), ('account', 'category'),
            ('task', 'category')} <= added  # also the relationships of the abstract parent


def test_fields_of_abstract_parents_are_copied_into_each_child(hard):
    _, operations = hard
    fields = dict((o[1], o[2]) for o in operations if o[0] == 'CreateModel')
    assert fields['Task'] == ['id', 'note', 'title']
    assert sorted(fields['Account']) == ['created_at', 'id', 'name', 'note', 'status']


def test_children_in_multi_table_inheritance_have_a_parent_link_and_no_id(hard):
    source, operations = hard
    fields = dict((o[1], o[2]) for o in operations if o[0] == 'CreateModel')
    assert fields['Employee'] == ['person_ptr', 'badge'] and fields['Manager'] == ['employee_ptr', 'level']
    assert ("models.OneToOneField(auto_created=True, on_delete=models.CASCADE, parent_link=True, primary_key=True, "
            "serialize=False, to='hard_cases.Person')") in source
    assert "bases=('hard_cases.Employee',)" in source


def test_meta_options_are_the_ones_django_records(hard):
    source, operations = hard
    options = dict((o[1], ast.literal_eval(o[3]['options']) if 'options' in o[3] else None)
                   for o in operations if o[0] == 'CreateModel')
    assert options['Person'] == {'ordering': ['name']}
    assert options['Manager'] == {'ordering': ['-level']}
    assert options['Employee'] == {'ordering': ['name']}  # inherited from its concrete parent, written explicitly
    assert options['Task'] == {'ordering': ['note']}  # the ordering of its abstract parent, not its name
    assert options['Account'] == {'ordering': ['note'], 'verbose_name': 'ledger account'}
    assert options['Tag'] is None


def test_related_names_of_abstract_parents_are_kept_for_django_to_resolve(hard):
    source, _ = hard
    assert "related_name='%(class)s_audited_items'" in source


def test_choices_and_references_are_written_as_migrations_do(hard):
    source, _ = hard
    assert "choices=[('open', 'Open'), ('closed', 'Closed')]" in source
    assert "to='hard_cases.Tag'" in source and "to='hard_cases.Employee'" in source
    assert 'Status.choices' not in source


def test_library_migration_has_defaults_as_values(tmp_path):
    source, _ = migration_of(LIBRARY_XMI, tmp_path)
    assert "default=decimal.Decimal('0.00')" in source and 'import decimal\n' in source
    assert "default='available'" in source and 'default=list' in source
    assert 'serialize=False' in source


DEFAULTS_MD = '''```mermaid
classDiagram
    class Event {
        +DateTime startsAt
        +Date day
        +UUID id
    }
```

```yaml uml2fmw
classes:
  Event:
    attributes:
      startsAt: {default: now}
      day: {default: today}
```
'''


def test_callable_defaults_import_their_modules(tmp_path):
    model = tmp_path / 'defaults.md'
    model.write_text(DEFAULTS_MD, encoding='utf-8')
    source, _ = migration_of(str(model), tmp_path)
    compile(source, '0001_initial.py', 'exec')
    assert 'from django.utils import timezone\n' in source and 'default=timezone.now' in source
    assert 'import datetime\n' in source and 'default=datetime.date.today' in source
    assert 'import uuid\n' in source and 'default=uuid.uuid4' in source


@pytest.mark.parametrize('diagram', ['''```mermaid
classDiagram
    class Status {
        <<enumeration>>
        open
    }
```
''', '''```mermaid
classDiagram
    class Base {
        <<abstract>>
        +String name
    }
```
'''])
def test_no_migration_without_concrete_models(tmp_path, diagram):
    model = tmp_path / 'empty.md'
    model.write_text(diagram, encoding='utf-8')
    source, generator = migration_of(str(model), tmp_path)
    assert source is None
    assert not any(f.endswith('0001_initial.py') and 'audit' not in f for f in all_files(generator.destination))


def test_readme_does_not_ask_for_the_first_makemigrations(tmp_path):
    generator, codes = generate_codes(LIBRARY_XMI, 'django', tmp_path)
    readme = codes[os.path.join(generator.destination, 'README.md')]
    getting_started = readme.split('## Getting started')[1].split('\n## ')[0]
    assert 'python manage.py migrate' in getting_started
    assert getting_started.index('python manage.py migrate') < getting_started.index('makemigrations library')
    assert 'replaces the whole folder, migrations included' in getting_started.replace('\n', ' ')
