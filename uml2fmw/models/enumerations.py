# -*- coding: utf-8 -*-
"""UML enumerations."""

from ..containers import DictBase
from .base import Base


class EnumerationLiteral(Base):
    """A literal of an enumeration."""


class Enumeration(Base):
    """A UML enumeration with its literals."""

    def __init__(self, id, name, literals=None, documentation=''):
        super(Enumeration, self).__init__(id=id, name=name, documentation=documentation)
        self.literals = list(literals or [])


class Enumerations(DictBase):
    """Enumerations of the model, keyed by id."""
