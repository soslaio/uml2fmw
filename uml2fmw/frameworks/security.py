# -*- coding: utf-8 -*-
"""Access control of the generated applications: roles and permissions per model.

Every generated application requires users to sign in. What each user can do
depends on its roles, and the roles come from the UML model:

* the tagged value ``roles`` of the model lists the roles (e.g.
  ``roles = "manager, clerk, auditor"``). Without it, the roles are ``admin``,
  ``editor`` and ``viewer``. The ``admin`` role always exists: it can do
  everything, including managing users and reading the audit log;
* the tagged values ``view_roles``, ``create_roles``, ``update_roles`` and
  ``delete_roles`` list the roles allowed to do each action. On a class they
  apply to that class (and its subclasses); on the model they change the
  default of every class. ``*`` means every role; an empty value, only
  ``admin``;
* by default every role can view, ``editor`` (when it exists) can also create
  and update, and only ``admin`` can delete.
"""

import re

from ..utils import snake_case

ACTIONS = ('view', 'create', 'update', 'delete')
ADMIN = 'admin'
DEFAULT_ROLES = (
    (ADMIN, 'Every permission, users and audit log'),
    ('editor', 'Views, creates and updates records'),
    ('viewer', 'Views records'),
)
ALL = ('*', 'all', 'any', 'everyone')


class Role(object):
    def __init__(self, name, description=''):
        self.name = name
        self.description = description

    def __repr__(self):
        return '<Role %s>' % self.name

    @property
    def label(self):
        return self.name.replace('_', ' ').capitalize()


class AccessControl(object):
    """Roles of the application and permissions of each entity of a schema."""

    def __init__(self, schema):
        self.schema = schema
        project = schema.project
        declared = project.tagged_values.value('roles')
        if declared:
            names = self._names(declared)
            self.roles = [Role(ADMIN, dict(DEFAULT_ROLES)[ADMIN])]
            for name in names:
                if name != ADMIN and name not in self.role_names:
                    self.roles.append(Role(name, dict(DEFAULT_ROLES).get(name, '')))
        else:
            self.roles = [Role(name, description) for name, description in DEFAULT_ROLES]
        self._cache = {}

    @property
    def role_names(self):
        return [role.name for role in getattr(self, 'roles', [])]

    @staticmethod
    def _names(text):
        return [snake_case(part) for part in re.split(r'[,;\s]+', text or '') if snake_case(part)]

    def _defaults(self):
        names = self.role_names
        editors = [ADMIN] + (['editor'] if 'editor' in names else [])
        return {'view': list(names), 'create': editors, 'update': editors, 'delete': [ADMIN]}

    def _parse(self, text, where):
        if text.strip().lower() in ALL:
            return list(self.role_names)
        allowed = [ADMIN]
        for name in self._names(text):
            if name in ALL:
                return list(self.role_names)
            if name not in self.role_names:
                self.schema.warn('Unknown role "%s" in %s; ignored. Declare it in the "roles" tagged value of the '
                                 'model.', name, where)
            elif name not in allowed:
                allowed.append(name)
        return [name for name in self.role_names if name in allowed]  # in declaration order

    def _tagged(self, element, action):
        value = element.tagged_values.value('%s_roles' % action)
        return value  # None when absent ('' means: only admin)

    def permissions(self, entity):
        """{action: [role names]} of an entity."""
        if id(entity) in self._cache:
            return self._cache[id(entity)]
        project = self.schema.project
        result = {}
        defaults = self._defaults()
        for action in ACTIONS:
            chain = [entity] + entity.ancestors
            value, where = None, None
            for item in chain:
                value = self._tagged(item.classe, action)
                if value is not None:
                    where = 'class "%s"' % item.classe.name
                    break
            if value is None:
                value = self._tagged(project, action)
                where = 'the model'
            result[action] = defaults[action] if value is None else self._parse(value, where)
            if action != 'view':
                # Changing data requires seeing it.
                for role in result[action]:
                    if role not in result.get('view', []):
                        self.schema.warn('Role "%s" can %s "%s" but not view it; view permission added.', role,
                                         action, entity.name)
                        result['view'].append(role)
        result['view'] = [name for name in self.role_names if name in result['view']]
        self._cache[id(entity)] = result
        return result

    def allowed(self, entity, role, action):
        return role in self.permissions(entity)[action]

    def matrix(self, entities):
        """{entity: {action: [roles]}} for a list of entities."""
        return dict((entity, self.permissions(entity)) for entity in entities)
