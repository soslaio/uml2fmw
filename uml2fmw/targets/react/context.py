# -*- coding: utf-8 -*-
"""React (TypeScript) frontend for the API frameworks.

The frontend is made of generic components (list, detail and form pages)
driven by a generated configuration of the models (``src/generated/models.ts``)
and typed by generated interfaces (``src/generated/types.ts``). The
configuration is serialized with ``json.dumps``, so names and labels from the
model can't break the generated code.
"""

import json

#: Kind of value (see mapping/api.py) -> TypeScript type.
TS_TYPES = {'string': 'string', 'text': 'string', 'email': 'string', 'url': 'string', 'uuid': 'string',
            'duration': 'string', 'binary': 'string', 'date': 'string', 'datetime': 'string', 'time': 'string',
            'integer': 'number', 'number': 'number', 'decimal': 'string', 'boolean': 'boolean', 'json': 'unknown'}

#: TypeScript global names that enumeration types must not shadow.
TS_GLOBALS = frozenset(['Array', 'Boolean', 'Date', 'Element', 'Error', 'Event', 'Function', 'JSON', 'Map', 'Math',
                        'Node', 'Number', 'Object', 'Promise', 'Record', 'RegExp', 'Request', 'Response', 'Set',
                        'String', 'Symbol', 'Window', 'Document', 'Partial', 'Required', 'Readonly', 'Pick',
                        'Omit'])
LIST_COLUMNS = 6


def ts_json(value, indent=2):
    return json.dumps(value, indent=indent, ensure_ascii=False)


class ReactApp(object):
    """Configuration and types of the React frontend, built from the API contract (:mod:`api`).

    ``api`` is the schema of any API backend (FastAPI, Spring Boot...): they all follow the same contract.
    """

    def __init__(self, api):
        self.api = api
        self.choices_names = {}
        for choices in api.choices:
            name = choices.name if choices.name not in TS_GLOBALS else choices.name + 'Choice'
            self.choices_names[choices.name] = name

    @property
    def title(self):
        return self.api.title

    # ------------------------------------------------------------------ types
    def _pk_type(self, entity):
        return 'number' if entity.pk_kind == 'int' else 'string'

    def _ts_type(self, field, write=False):
        if field.is_many_to_many:
            return '%s[]' % self._pk_type(field.target) if write else 'ObjectRef[]'
        if field.is_foreign_key:
            base = self._pk_type(field.target) if write else 'ObjectRef'
            return base + ' | null'
        if field.has_choices:
            base = self.choices_names[field.choices.name]
        elif field.is_list_json:
            base = 'unknown[]'
        else:
            base = TS_TYPES[field.kind]
        return base + ' | null' if field.is_nullable else base

    @property
    def enum_types(self):
        return ['export type %s = %s;' % (self.choices_names[c.name],
                                          ' | '.join(json.dumps(value) for _, value, _ in c.members) or 'string')
                for c in self.api.choices]

    def interfaces(self):
        """Sources of the Read/Write interfaces of every API entity."""
        sources = []
        for entity in self.api.api_models:
            read = []
            if entity.pk_field is None:
                read.append('  id: number;')
            for field in entity.api_fields:
                if field.is_foreign_key:
                    read.append('  %s: %s | null;' % (field.column_name, self._pk_type(field.target)))
                read.append('  %s: %s;' % (field.name, self._ts_type(field)))
            write = []
            for field in entity.create_fields:
                optional = '' if field.is_required_on_create else '?'
                write.append('  %s%s: %s;' % (field.write_name, optional, self._ts_type(field, write=True)))
            sources.append('export interface %sRead {\n%s\n}' % (entity.name, '\n'.join(read)))
            sources.append('export interface %sWrite {\n%s\n}' % (entity.name, '\n'.join(write) or '  // no fields'))
        return sources

    # ---------------------------------------------------------- configuration
    def _input_type(self, field):
        return field.kind

    def _field_config(self, entity, field, listed):
        config = {
            'name': field.name,
            'writeName': field.write_name,
            'label': field.verbose_name[:1].upper() + field.verbose_name[1:],
            'type': self._input_type(field),
            'required': field.is_required_on_create,
            'nullable': field.is_nullable,
            'readOnly': not field.is_editable,
            'primaryKey': field.is_primary_key,
            'listed': listed,
        }
        if field.help_text:
            config['helpText'] = field.help_text
        if 'max_length' in field.values and not field.is_relation and not field.has_choices:
            config['maxLength'] = field.values['max_length']
        if field.has_choices:
            config['options'] = [{'value': value, 'label': label} for _, value, label in field.choices.members]
        if field.is_relation:
            config['target'] = field.target.url_path
        if field.field_class == 'DecimalField':
            config['step'] = '0.' + '0' * (field.values.get('decimal_places', 2) - 1) + '1' \
                if field.values.get('decimal_places', 2) > 0 else '1'
        if field.default is not None and field.default.json_value is not None:
            config['default'] = field.default.json_value
        return config

    def model_configs(self):
        configs = []
        menu = set(id(m) for m in self.api.view_models)
        for entity in self.api.api_models:
            listable = [f for f in entity.api_fields
                        if not f.is_many_to_many and f.field_class not in ('TextField', 'JSONField')]
            listed = set(id(f) for f in listable[:LIST_COLUMNS])
            configs.append({
                'key': entity.url_path,
                'name': entity.name,
                'label': entity.title,
                'labelPlural': entity.title_plural,
                'endpoint': '/api/%s' % entity.url_path,
                'primaryKey': entity.pk_name,
                'primaryKeyType': self._pk_type(entity),
                'labelField': entity.representation_field,
                'menu': id(entity) in menu,
                'description': entity.classe.documentation,
                'fields': [self._field_config(entity, f, id(f) in listed) for f in entity.api_fields],
            })
        return configs

    @property
    def models_source(self):
        return ts_json(self.model_configs())

    @property
    def title_source(self):
        return json.dumps(self.title, ensure_ascii=False)

    @property
    def description_source(self):
        return json.dumps(self.api.project.documentation, ensure_ascii=False)


def template_context(project, context):
    """Variables available to the templates of the react scaffold (needs the API context)."""
    return {'ui': ReactApp(context['app'])}
