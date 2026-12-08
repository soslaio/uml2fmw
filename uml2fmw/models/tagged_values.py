# -*- coding: utf-8 -*-
"""Tagged values of UML elements."""

from ..containers import DictBase
from .base import Base


class TaggedValue(Base):
    """A ``name = value`` pair attached to a UML element."""

    def __init__(self, name, value='', tagv_type='', id=None):
        super(TaggedValue, self).__init__(id=id if id is not None else name, name=name)
        self.value = '' if value is None else value
        # The name can't simply be 'type', as that would shadow the builtin in templates.
        self.tagv_type = tagv_type or ''

    def __repr__(self):
        return '<TaggedValue %s=%r>' % (self.name, self.value)

    @property
    def widget_related_name(self):
        """Name of a widget-related tagged value ('widget:size' -> 'size')."""
        return self.name.split(':', 1)[1]


class TaggedValues(DictBase):
    """Tagged values of an element, keyed by name, in declaration order."""

    key_attr = 'name'

    def value(self, name, default=None):
        """Value of tagged value ``name`` or ``default`` when absent."""
        tagged_value = self.get(name)
        return tagged_value.value if tagged_value is not None else default

    @property
    def not_widget_related(self):
        """Tagged values not related to the widget (no ':' in the name)."""
        return TaggedValues({k: v for k, v in self.items() if ':' not in k})

    @property
    def widget_related(self):
        """Tagged values related to the widget ('widget:<option>')."""
        return TaggedValues({k: v for k, v in self.items() if ':' in k})
