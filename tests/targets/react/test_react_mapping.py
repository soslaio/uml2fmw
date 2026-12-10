# -*- coding: utf-8 -*-
"""Rules used to render the API contract as the configuration and the types of the React frontend."""

import json

from support import LIBRARY_XMI, Enumeration, EnumerationLiteral, cls, project
from uml2fmw.mapping.api import ApiSchema
from uml2fmw.readers import load_project
from uml2fmw.targets.react.context import ReactApp


def test_react_configuration_and_types():
    app = ApiSchema(load_project(LIBRARY_XMI))
    ui = ReactApp(app)
    configs = dict((c['name'], c) for c in json.loads(ui.models_source))
    book = configs['Book']
    assert (book['key'], book['endpoint'], book['primaryKey'], book['labelField']) == \
        ('books', '/api/books', 'id', 'title')
    fields = dict((f['name'], f) for f in book['fields'])
    assert fields['authors']['type'] == 'refs' and fields['authors']['writeName'] == 'author_ids'
    assert fields['authors']['target'] == 'authors' and fields['authors']['required'] is True
    assert fields['publisher']['type'] == 'ref' and fields['publisher']['nullable'] is True
    assert fields['price']['step'] == '0.01' and fields['price']['default'] == '0.00'
    assert fields['isbn']['maxLength'] == 13 and fields['isbn']['helpText'] == '13 digits, without dashes.'
    copy_status = dict((f['name'], f) for f in configs['Copy']['fields'])['status']
    assert copy_status['options'][1] == {'value': 'on loan', 'label': 'On loan'}
    assert copy_status['default'] == 'available'
    assert configs['Member']['menu'] is True
    assert "export type CopyStatus = \"available\" | \"on loan\" | \"lost\";" in ui.enum_types
    interfaces = '\n'.join(ui.interfaces())
    assert '  author_ids: number[];' in interfaces and '  publisher_id?: number | null;' in interfaces
    assert '  authors: ObjectRef[];' in interfaces


def test_react_enumeration_names_avoid_typescript_globals():
    enum = Enumeration('E', 'Date', [EnumerationLiteral('a', 'x')])
    ui = ReactApp(ApiSchema(project([cls('Thing')], enumerations=[enum])))
    assert ui.enum_types == ['export type DateChoice = "x";']
