# -*- coding: utf-8 -*-
"""Operations (methods) of the classes."""

from ..containers import ListBase
from .base import Base
from .relationships import Multiplicity


class Parameter(Multiplicity, Base):
    """Parameter or return value of an operation.

    The type fields work as in :class:`~uml2fmw.models.attributes.Attribute`: ``attr_type`` is the type *name* as
    written in the model (``None`` when the model gives no type), and ``type_id``/``type_kind`` identify another
    element of the model ('class', 'enumeration' or 'datatype'; 'primitive' for the primitive types).
    ``direction`` is 'in', 'out', 'inout' or 'return'.
    """

    def __init__(self, name='', attr_type=None, type_id=None, type_kind=None, lower=1, upper=1, direction='in',
                 documentation=''):
        super(Parameter, self).__init__(name=name, documentation=documentation)
        self.attr_type = attr_type
        self.type_id = type_id
        self.type_kind = type_kind or ('primitive' if attr_type else None)
        self.lower = lower
        self.upper = upper
        self.direction = direction or 'in'

    @property
    def signature(self):
        """Type as shown in ``--show-object``: 'Real', 'Book[*]' or '?' when the model gives no type."""
        text = self.attr_type or '?'
        return text + '[*]' if self.is_many else text

    def __str__(self):
        return 'Parameter "%s: %s"' % (self.name, self.signature)


class Operation(Base):
    """Operation (method) of a class: parameters, optional return value and the static/abstract classifiers."""

    def __init__(self, id, name, parameters=None, return_type=None, visibility='public', is_static=False,
                 is_abstract=False, documentation=''):
        super(Operation, self).__init__(id=id, name=name, documentation=documentation)
        self.parameters = parameters if parameters is not None else ListBase()
        self.return_type = return_type  # A Parameter with direction 'return', or None.
        self.visibility = visibility or 'public'
        self.is_static = is_static
        self.is_abstract = is_abstract

    @property
    def signature(self):
        """'lateFee(days: Integer): Real'."""
        text = '%s(%s)' % (self.name, ', '.join('%s: %s' % (p.name, p.signature) for p in self.parameters))
        return text + ': ' + self.return_type.signature if self.return_type is not None else text

    def __str__(self):
        flags = ' static' if self.is_static else ''
        flags += ' abstract' if self.is_abstract else ''
        return 'Operation %s%s' % (self.signature, flags)


class Operations(ListBase):
    """Operations of a class, in declaration order (the order decides which overload is kept)."""

    def __str__(self):
        return ''.join('\n  %s' % operation for operation in self)
