# -*- coding: utf-8 -*-
"""Base class shared by every UML model object."""


class Base(object):
    """Common data of UML elements: identifier, name and documentation."""

    def __init__(self, id=None, name='', documentation=''):
        self.id = id
        self.name = name or ''
        self.documentation = documentation or ''

    def __repr__(self):
        return '<%s %r>' % (type(self).__name__, self.name)

    @property
    def lower_name(self):
        """Name in lower case."""
        return self.name.lower()
