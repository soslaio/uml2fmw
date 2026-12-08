# -*- coding: utf-8 -*-
"""Relationships between the classes of the model: generalizations and associations."""

import re

from ..containers import DictBase
from .base import Base
from .stereotypes import Stereotypes
from .tagged_values import TaggedValues

#: Value used for an unbounded upper multiplicity ('*').
MANY = None


def parse_multiplicity(text, default=(1, 1)):
    """Parse multiplicities such as '1', '0..1', '*', '1..*', '0..n'. Returns ``(lower, upper)``.

    An unbounded upper value is returned as ``None``.
    """
    if text is None or not str(text).strip():
        return default
    text = str(text).strip()

    def bound(value):
        value = value.strip()
        if value in ('*', 'n', 'N', '-1'):
            return MANY
        return int(value)

    try:
        if '..' in text:
            lower, upper = text.split('..', 1)
            lower = bound(lower)
            return (0 if lower is MANY else lower), bound(upper)
        value = bound(text)
        return (0, MANY) if value is MANY else (value, value)
    except ValueError:
        match = re.match(r'^\s*(\d+)', text)
        return (int(match.group(1)), int(match.group(1))) if match else default


class Multiplicity(object):
    """Mixin for elements with a ``lower``/``upper`` multiplicity."""

    lower = 1
    upper = 1

    @property
    def is_many(self):
        """Upper bound greater than one (or unbounded)."""
        return self.upper is MANY or self.upper > 1

    @property
    def is_optional(self):
        return self.lower == 0

    @property
    def multiplicity(self):
        upper = '*' if self.upper is MANY else str(self.upper)
        return upper if str(self.lower) == upper else '%s..%s' % (self.lower, upper)


class Relationship(Base):
    """Generic relationship between two classes."""

    from_id = None
    to_id = None


class Generalization(Relationship):
    """'child' is a specialization of 'parent'.

    ``from_id``/``to_id`` are kept for compatibility: from = parent, to = child.
    """

    def __init__(self, id, parent_id, child_id):
        super(Generalization, self).__init__(id=id)
        self.parent_id = parent_id
        self.child_id = child_id

    @property
    def from_id(self):
        return self.parent_id

    @property
    def to_id(self):
        return self.child_id


class Generalizations(DictBase):
    """Generalizations of the model, keyed by id."""


class AssociationEnd(Multiplicity, Base):
    """One end of a binary association.

    The end is *typed* by ``class_id``; its multiplicity tells how many
    instances of that class are linked to one instance of the opposite end.
    ``aggregation == 'composite'`` means the opposite end is the whole and
    this end is the part.
    """

    def __init__(self, class_id, name='', id=None, lower=1, upper=1, aggregation='none',
                 navigable=False, tagged_values=None, documentation=''):
        super(AssociationEnd, self).__init__(id=id, name=name, documentation=documentation)
        self.class_id = class_id
        self.lower = lower
        self.upper = upper
        self.aggregation = aggregation or 'none'
        self.navigable = navigable
        self.tagged_values = tagged_values if tagged_values is not None else TaggedValues()

    def __repr__(self):
        return '<AssociationEnd %s:%s [%s]>' % (self.name, self.class_id, self.multiplicity)

    @property
    def is_composite(self):
        return self.aggregation == 'composite'


class Association(Relationship):
    """Binary association, navigated from ``source`` to ``target``."""

    def __init__(self, id, source, target, name='', tagged_values=None, stereotypes=None,
                 documentation='', implicit=False):
        super(Association, self).__init__(id=id, name=name, documentation=documentation)
        self.source = source
        self.target = target
        self.tagged_values = tagged_values if tagged_values is not None else TaggedValues()
        self.stereotypes = stereotypes if stereotypes is not None else Stereotypes()
        # True when created from an attribute typed by a class instead of a drawn association.
        self.implicit = implicit

    def __repr__(self):
        return '<Association %r %s -> %s>' % (self.name, self.source, self.target)

    @property
    def from_id(self):
        """Id of the source class."""
        return self.source.class_id

    @property
    def to_id(self):
        """Id of the target class."""
        return self.target.class_id

    @property
    def ends(self):
        return self.source, self.target


class Associations(DictBase):
    """Associations of the model, keyed by id."""
