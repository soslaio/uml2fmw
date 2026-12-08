# -*- coding: utf-8 -*-
"""Roles and permissions generated from the UML model (uml2fmw.frameworks.security)."""

from conftest import Generalization, attr, cls, project, tags
from uml2fmw.frameworks.api import ApiSchema
from uml2fmw.frameworks.django import DjangoApp


def build(*classes, model_tags=None, **kwargs):
    p = project(classes, **kwargs)
    for name, value in (model_tags or {}).items():
        p.tagged_values.add(tags(**{name: value})[name])
    return ApiSchema(p)


def entity(app, name):
    return next(m for m in app.models if m.name == name)


def test_default_roles_and_permissions():
    app = build(cls('Book', attr('title')))
    assert app.access.role_names == ['admin', 'editor', 'viewer']
    assert entity(app, 'Book').permissions == {
        'view': ['admin', 'editor', 'viewer'], 'create': ['admin', 'editor'], 'update': ['admin', 'editor'],
        'delete': ['admin']}


def test_roles_declared_in_the_model():
    app = build(cls('Book'), model_tags={'roles': 'librarian, member'})
    assert app.access.role_names == ['admin', 'librarian', 'member']  # admin always exists
    # Without an 'editor' role, only admin changes data by default.
    assert entity(app, 'Book').permissions == {'view': ['admin', 'librarian', 'member'], 'create': ['admin'],
                                               'update': ['admin'], 'delete': ['admin']}


def test_class_and_model_tags():
    app = build(cls('Book', tags={'create_roles': 'librarian', 'delete_roles': ''}),
                cls('Loan', tags={'view_roles': 'librarian', 'update_roles': '*'}),
                model_tags={'roles': 'librarian member', 'delete_roles': 'librarian'})
    book, loan = entity(app, 'Book'), entity(app, 'Loan')
    assert book.permissions['create'] == ['admin', 'librarian']
    assert book.permissions['delete'] == ['admin']                 # empty: only admin
    assert loan.permissions['delete'] == ['admin', 'librarian']    # model default
    assert loan.permissions['update'] == ['admin', 'librarian', 'member']  # '*'
    # Changing data requires seeing it: 'member' can update Loan, so it can view it too.
    assert loan.permissions['view'] == ['admin', 'librarian', 'member']
    assert any('"member" can update "Loan" but not view it' in w for w in app.warnings)


def test_subclasses_inherit_the_rules_of_their_parents():
    app = build(cls('Document', tags={'view_roles': 'editor'}), cls('Invoice'),
                generalizations=[Generalization('g', 'Document', 'Invoice')])
    assert entity(app, 'Invoice').permissions['view'] == ['admin', 'editor']


def test_unknown_roles_are_ignored_with_a_warning():
    app = build(cls('Book', tags={'view_roles': 'editor, wizard'}))
    assert entity(app, 'Book').permissions['view'] == ['admin', 'editor']
    assert any('Unknown role "wizard"' in w for w in app.warnings)


def test_names_used_by_the_application_are_avoided():
    app = build(cls('User', attr('name')), cls('AuditLog', attr('message')))
    assert entity(app, 'User').url_path == 'app-users'  # /api/users is the user administration
    assert entity(app, 'AuditLog').table_name == 'audit_log_data'
    django = DjangoApp(project([cls('Thing', tags={'db_table': 'auth_user'})]))
    assert dict(django.models[0].meta_values)['db_table'] == 'auth_user_data'
    assert any('used by the generated application' in w for w in django.warnings)
