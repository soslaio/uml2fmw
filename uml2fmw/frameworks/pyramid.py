# -*- coding: utf-8 -*-
"""Helpers for the Pyramid (SQLAlchemy + colander/deform) scaffold."""

import logging

from ..utils import parse_bool
from .django import normalize_type
from .schema import format_literal
from .security import AccessControl

logger = logging.getLogger(__name__)


class _Entity(object):
    """What the access control needs to know about a class."""

    def __init__(self, classe):
        self.classe = classe
        self.name = classe.name

    @property
    def ancestors(self):
        result, pending = [], list(self.classe.parents)
        while pending:
            parent = pending.pop(0)
            if all(a.classe is not parent for a in result):
                result.append(_Entity(parent))
                pending.extend(parent.parents)
        return result


class _Access(object):
    def __init__(self, project):
        self.project = project

    def warn(self, message, *args):
        logger.warning(message, *args)


#: Normalized UML/XMI type name -> SQLAlchemy column type.
SQLALCHEMY_TYPES = {
    'string': 'String', 'str': 'String', 'varchar': 'String', 'char': 'String',
    'email': 'String', 'url': 'String', 'uri': 'String', 'slug': 'String', 'uuid': 'String(36)',
    # No upload support in this scaffold: files are stored as paths.
    'file': 'String(255)', 'filedata': 'String(255)', 'image': 'String(255)',
    'text': 'Text',
    'integer': 'Integer', 'int': 'Integer', 'unlimitednatural': 'Integer', 'short': 'Integer',
    'long': 'BigInteger', 'biginteger': 'BigInteger',
    'boolean': 'Boolean', 'bool': 'Boolean',
    'real': 'Float', 'float': 'Float', 'double': 'Float',
    'decimal': 'Numeric', 'numeric': 'Numeric',
    'date': 'Date', 'datetime': 'DateTime', 'timestamp': 'DateTime', 'time': 'Time',
}


class PyramidHelper(object):
    """Object available as ``pyramid`` in the templates of the pyramid scaffold."""

    def __init__(self, project):
        self.project = project
        self.access = AccessControl(_Access(project))
        self._entities = dict((c.id, _Entity(c)) for c in project.classes)

    def permissions(self, classe):
        return self.access.permissions(self._entities[classe.id])

    @property
    def session_secret(self):
        import secrets
        return secrets.token_urlsafe(48)

    @property
    def roles_source(self):
        return format_literal([(role.name, role.label, role.description) for role in self.access.roles])

    @property
    def permissions_source(self):
        """Permissions of each class, keyed by the route name of its page (class name in lower case)."""
        permissions = {}
        for classe in self.project.classes:
            permissions[classe.lower_name] = dict((action, tuple(roles)) for action, roles in
                                                  self.permissions(classe).items())
        return format_literal(permissions)

    @property
    def role_lines(self):
        """Roles, one per line (README)."""
        return '\n'.join('- %s: %s' % (role.name, role.description or role.label) for role in self.access.roles)

    @property
    def permission_lines(self):
        """Roles allowed to view/create/update/delete each class with pages, one class per line (README)."""
        lines = []
        for classe in self.project.classes:
            if classe.is_view_class:
                permissions = self.permissions(classe)
                lines.append('- %s: %s' % (classe.name, '; '.join(
                    '%s: %s' % (action, ', '.join(permissions[action]))
                    for action in ('view', 'create', 'update', 'delete'))))
        return '\n'.join(lines) or '- (no class has the view_class stereotype)'

    def column_type(self, attribute):
        """SQLAlchemy type of an attribute.

        Types written in SQLAlchemy syntax in the model (e.g. 'String(50)', as in
        Visual Paradigm models made for this scaffold) are kept as they are; UML
        primitive types ('Real', 'UnlimitedNatural'...) and enumerations are translated.
        """
        if attribute.type_kind == 'enumeration' and attribute.type_id in self.project.enumerations:
            enumeration = self.project.enumerations[attribute.type_id]
            literals = ', '.join(repr(literal.name) for literal in enumeration.literals)
            return 'Enum(%s, name=%r)' % (literals, enumeration.name.lower())
        if attribute.type_kind == 'datatype' or attribute.is_many:
            return 'JSON'  # structured data types and multi-valued attributes
        if not attribute.attr_type:
            return 'String'
        base, args = normalize_type(attribute.attr_type)
        if '(' in attribute.attr_type or base not in SQLALCHEMY_TYPES:
            return attribute.attr_type
        return SQLALCHEMY_TYPES[base]

    # ------------------------------------------------------------ keys/relations
    @staticmethod
    def _is_primary_key(attribute):
        return bool(parse_bool(attribute.tagged_values.value('primary_key', False))) or attribute.is_id

    def _root(self, classe):
        """Topmost ancestor (single table inheritance: the class that owns the table)."""
        while classe.parents:
            classe = next(iter(classe.parents))
        return classe

    def primary_key(self, classe):
        """Primary key attribute of the class (or of its table), or None."""
        root = self._root(classe)
        return next((a for a in root.attributes.plain_attributes if self._is_primary_key(a)), None)

    def needs_primary_key(self, classe):
        """Whether an 'id' primary key must be added to the class (root classes without one)."""
        return not classe.parents and self.primary_key(classe) is None

    def _foreign_key_column(self, attribute):
        return '%s_id' % attribute.name

    def _has_attribute(self, classe, name):
        classes = [classe]
        while classes:
            current = classes.pop()
            if name in current.attributes:
                return True
            classes.extend(current.parents)
        return False

    def is_supported_relationship(self, attribute):
        """Only to-one associations are generated (the foreign key goes in the source table)."""
        return not attribute.is_many

    def foreign_key(self, classe, attribute):
        """Foreign key column needed by a to-one association attribute ('' if already modelled)."""
        column = self._foreign_key_column(attribute)
        if self._has_attribute(classe, column):
            return ''
        target = self.project.classes[attribute.to_id]
        key = self.primary_key(target)
        key_type = self.column_type(key) if key is not None else 'Integer'
        return '%s = Column(%s, ForeignKey("%s.%s"))' % (column, key_type, self._root(target).tablename,
                                                         key.name if key is not None else 'id')

    def relationship_options(self, classe, attribute):
        """Extra arguments of relationship(): the foreign key used and, for self references, the remote side."""
        options = ['foreign_keys="%s.%s"' % (classe.name, self._foreign_key_column(attribute))]
        target = self.project.classes[attribute.to_id]
        if self._root(target) is self._root(classe):
            key = self.primary_key(target)
            options.append('remote_side="%s.%s"' % (self._root(target).name, key.name if key is not None else 'id'))
        return ', '.join(options)


def template_context(project, **options):
    """Variables available to the templates of the pyramid scaffold."""
    return {'pyramid': PyramidHelper(project)}
