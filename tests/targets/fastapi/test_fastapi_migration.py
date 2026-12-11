# -*- coding: utf-8 -*-
"""The initial Alembic revision of a generated FastAPI project (rendered, not executed)."""

import ast
import os
import re

import pytest

from support import LONG_IDENTIFIERS_MD, MIGRATIONS_MD, generate_codes

PATH = os.path.join('backend', 'migrations', 'versions', '0001_initial.py')


def revision_of(model, tmp_path, name='revision'):
    generator, codes = generate_codes(model, 'fastapi', tmp_path / name, frontend='none')
    return codes[os.path.join(generator.destination, PATH)], generator


def calls_of(source, function):
    """Calls of ``upgrade()`` or ``downgrade()`` whose last name is ``function``, as (arguments, keywords)."""
    tree = ast.parse(source)
    body = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == function)
    result = []
    for node in ast.walk(body):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            result.append((node.func.attr, node.args, dict((k.arg, k.value) for k in node.keywords)))
    return result


def tables_of(source):
    """{table: source of its create_table call} in the order of upgrade()."""
    tree = ast.parse(source)
    body = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'upgrade')
    return dict((ast.literal_eval(n.value.args[0]), ast.get_source_segment(source, n.value))
                for n in body.body if isinstance(n, ast.Expr) and isinstance(n.value, ast.Call)
                and n.value.func.attr == 'create_table')


@pytest.fixture(scope='module')
def hard(tmp_path_factory):
    source, generator = revision_of(MIGRATIONS_MD, tmp_path_factory.mktemp('hard'))
    return source, tables_of(source)


def test_revision_compiles_and_does_not_import_the_application(hard):
    source, _ = hard
    compile(source, '0001_initial.py', 'exec')
    imports = [n for n in ast.walk(ast.parse(source)) if isinstance(n, (ast.Import, ast.ImportFrom))]
    found = sorted((getattr(n, 'module', None) or '', n.names[0].name) for n in imports)
    assert found == [('', 'hashlib'), ('', 'sqlalchemy'), ('alembic', 'op')]
    assert "revision = '0001_initial'" in source and 'down_revision = None' in source
    assert 'app.' not in source and 'enums.' not in source


def test_every_table_of_the_application_is_created(hard):
    _, tables = hard
    assert set(tables) == {
        'auth_user', 'auth_user_role', 'auth_session', 'auth_login_attempt', 'audit_log', 'profile', 'person',
        'employee', 'manager', 'customer', 'tag', 'receipt', 'account', 'task', 'task_tags', 'task_related',
        'department', 'team'}


def test_tables_follow_the_tables_they_reference(hard):
    _, tables = hard
    order = list(tables)
    for table, text in tables.items():
        for referred in re.findall(r"\['(\w+)\.\w+'\]", text):
            if referred != table:
                assert order.index(referred) < order.index(table), (table, referred)


def test_a_cycle_of_foreign_keys_is_closed_after_the_tables(hard):
    source, tables = hard
    assert "fk_department_team_id_team" not in tables['department']
    assert "fk_team_department_id_department" in tables['team']
    added = [c for c in calls_of(source, 'upgrade') if c[0] == 'create_foreign_key']
    assert len(added) == 1
    assert "batch_op.create_foreign_key(op.f('fk_department_team_id_team'), 'team', ['team_id'], ['id']" in source
    dropped = [c for c in calls_of(source, 'downgrade') if c[0] == 'drop_constraint']
    assert len(dropped) == 1
    # the foreign key goes before any table is dropped
    downgrade = source[source.index('def downgrade'):]
    assert downgrade.index('drop_constraint') < downgrade.index("op.drop_table('team')")


def test_downgrade_drops_every_table_in_reverse_order(hard):
    source, tables = hard
    dropped = [ast.literal_eval(args[0]) for name, args, _ in calls_of(source, 'downgrade') if name == 'drop_table']
    assert dropped == list(reversed(list(tables)))


def test_columns_are_explicit_about_nulls_and_enumerations_are_literal(hard):
    _, tables = hard
    assert "sa.Column('bio', sa.String(255), nullable=False)" in tables['profile']
    assert "sa.Column('category_id', sa.Integer, nullable=True)" in tables['account']
    assert "sa.Enum('open', 'closed', name='status', native_enum=False, length=6)" in tables['account']


def test_unique_foreign_keys_and_the_names_of_the_naming_convention(hard):
    _, tables = hard
    account = tables['account']
    assert "sa.UniqueConstraint('profile_id', name=op.f('uq_account_profile_id'))" in account
    assert ("sa.ForeignKeyConstraint(['profile_id'], ['profile.id'], name=op.f('fk_account_profile_id_profile'), "
            "ondelete='RESTRICT')") in account
    assert "sa.PrimaryKeyConstraint('id', name=op.f('pk_account'))" in account


def test_joined_table_inheritance(hard):
    _, tables = hard
    assert "sa.Column('entity_type', sa.String(50), nullable=False)" in tables['person']
    employee = tables['employee']
    assert ("sa.ForeignKeyConstraint(['id'], ['person.id'], name=op.f('fk_employee_id_person'), "
            "ondelete='CASCADE')") in employee
    assert "sa.PrimaryKeyConstraint('id', name=op.f('pk_employee'))" in employee
    assert "entity_type" not in employee
    assert "['employee.id']" in tables['manager']
    assert "['employee.id']" in employee  # the self reference stays inside the table


def test_association_tables_have_a_composite_key_and_cascade(hard):
    _, tables = hard
    assert "sa.PrimaryKeyConstraint('task_id', 'tag_id', name=op.f('pk_task_tags'))" in tables['task_tags']
    assert "ondelete='CASCADE'" in tables['task_tags']
    assert "sa.PrimaryKeyConstraint('from_task_id', 'to_task_id', name=op.f('pk_task_related'))" \
        in tables['task_related']


def test_security_tables_come_first(hard):
    _, tables = hard
    assert list(tables)[:5] == ['auth_user', 'auth_user_role', 'auth_session', 'auth_login_attempt', 'audit_log']


def test_names_longer_than_the_limit_are_shortened_by_the_revision(tmp_path):
    source, _ = revision_of(LONG_IDENTIFIERS_MD, tmp_path)
    long_names = re.findall(r"op\.f\(shorten\('(\w+)'\)\)", source)
    assert len(long_names) == 5 and all(len(n) > 63 for n in long_names)  # three foreign keys and two indexes
    assert all(len(n) <= 63 for n in re.findall(r"op\.f\('(\w+)'\)", source))
    assert 'def shorten(name)' in source and 'max_identifier_length' in source


def test_indexes_of_a_model(tmp_path):
    source, _ = revision_of(LONG_IDENTIFIERS_MD, tmp_path)
    compile(source, '0001_initial.py', 'exec')
    assert 'unique=True)' in source  # unique and indexed: one unique index, no constraint
    assert 'sa.UniqueConstraint' not in tables_of(source)['registro_de_atividade_complementar_do_curso']


def test_readme_does_not_ask_for_the_first_revision(tmp_path):
    generator, codes = generate_codes(MIGRATIONS_MD, 'fastapi', tmp_path / 'readme', frontend='none')
    readme = codes[os.path.join(generator.destination, 'README.md')]
    assert 'alembic upgrade head' in readme
    assert 'revision --autogenerate -m "initial"' not in readme
    assert 'replaces' in readme and 'migrations' in readme
