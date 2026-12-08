# -*- coding: utf-8 -*-
"""Stereotypes of UML elements."""

from ..containers import ListBase
from .base import Base


class Stereotype(Base):
    """A stereotype applied to a UML element."""


class Stereotypes(ListBase):
    """Stereotypes applied to an element."""

    def has(self, name):
        """Whether a stereotype called ``name`` (case-insensitive) is applied."""
        name = name.lower()
        return any(s.name.lower() == name for s in self)

    @property
    def names(self):
        return [s.name for s in self]
