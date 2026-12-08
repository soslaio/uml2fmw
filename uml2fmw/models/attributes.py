# -*- coding: utf-8 -*-
"""Attributes of the classes."""

import logging

from ..containers import DictBase
from .base import Base
from .relationships import Multiplicity
from .stereotypes import Stereotypes
from .tagged_values import TaggedValues

logger = logging.getLogger(__name__)

COLANDER_ATTRIBUTES = ('title', 'description', 'missing_msg', 'widget', 'validator', 'exclude', 'default')


class Attribute(Multiplicity, Base):
    """Attribute of a class.

    ``attr_type`` is the type *name* as written in the model ('String',
    'Integer', 'String(50)', ...). When the type is another element of the
    model, ``type_id`` holds its id and ``type_kind`` tells what it is
    ('class', 'enumeration' or 'datatype'); primitive types have
    ``type_kind == 'primitive'``.
    """

    def __init__(self, id, name, attr_type=None, type_id=None, type_kind=None, tagged_values=None,
                 stereotypes=None, lower=1, upper=1, default=None, default_literal=None,
                 documentation='', is_static=False, is_derived=False, is_id=False, aggregation='none'):
        super(Attribute, self).__init__(id=id, name=name, documentation=documentation)
        self.attr_type = attr_type
        self.type_id = type_id
        self.type_kind = type_kind or ('primitive' if attr_type else None)
        self.tagged_values = tagged_values if tagged_values is not None else TaggedValues()
        self.stereotypes = stereotypes if stereotypes is not None else Stereotypes()
        self.lower = lower
        self.upper = upper
        self.default = default                  # Literal default value, as text.
        self.default_literal = default_literal  # Enumeration literal name used as default.
        self.is_static = is_static
        self.is_derived = is_derived
        self.is_id = is_id
        self.aggregation = aggregation or 'none'

    def __str__(self):
        return 'Attribute "%s"' % self.name

    @property
    def colander_tagged_values(self):
        """Tagged values related to colander schemas."""
        return TaggedValues([tv for tv in self.tagged_values if tv.name in COLANDER_ATTRIBUTES])

    @property
    def is_association_attribute(self):
        """Whether the attribute represents an association."""
        return isinstance(self, AssociationAttribute)


class AssociationAttribute(Attribute):
    """Attribute of the source class of an association, pointing to the target class."""

    def __init__(self, association, name, id=None, stereotypes=None, documentation=''):
        target = association.target
        tagged_values = TaggedValues(association.tagged_values)
        for tv in target.tagged_values:
            tagged_values.add(tv)
        if stereotypes is None:
            stereotypes = association.stereotypes
        super(AssociationAttribute, self).__init__(
            id=id or target.id or association.id, name=name, type_id=target.class_id, type_kind='class',
            tagged_values=tagged_values, stereotypes=stereotypes,
            lower=target.lower, upper=target.upper, aggregation=target.aggregation,
            documentation=documentation or target.documentation or association.documentation)
        self.association = association

    @property
    def from_id(self):
        """Id of the class that owns the attribute."""
        return self.association.from_id

    @property
    def to_id(self):
        """Id of the referenced class."""
        return self.association.to_id


class Attributes(DictBase):
    """Attributes of a class, keyed by name, in declaration order."""

    key_attr = 'name'

    def __str__(self):
        return ''.join('\n  %s' % attr for attr in self)

    def add(self, item, key=None):
        key = key if key is not None else item.name
        if key in self:
            # Keep both (e.g. an attribute and an association role with the same name);
            # the framework adapters decide how to name them.
            logger.warning('Duplicated attribute name "%s".', key)
            counter = 2
            while '%s~%d' % (key, counter) in self:
                counter += 1
            key = '%s~%d' % (key, counter)
        super(Attributes, self).add(item, key)

    @property
    def association_attributes(self):
        """Attributes that represent associations."""
        return self.filter('is_association_attribute', True)

    @property
    def plain_attributes(self):
        """Attributes that don't represent associations."""
        return self.filter('is_association_attribute', False)


# Backwards compatible name.
Atributos = Attributes
