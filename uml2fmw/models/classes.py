# -*- coding: utf-8 -*-
"""Classes of the UML model."""

import logging

from ..containers import DictBase
from .attributes import Attributes
from .base import Base
from .operations import Operations
from .stereotypes import Stereotypes
from .tagged_values import TaggedValues

logger = logging.getLogger(__name__)


class Classe(Base):
    """A class of the model."""

    def __init__(self, id, name, attributes=None, tagged_values=None, stereotypes=None,
                 is_abstract=False, documentation='', operations=None):
        super(Classe, self).__init__(id=id, name=name, documentation=documentation)
        self.attributes = attributes if attributes is not None else Attributes()
        self.operations = operations if operations is not None else Operations()
        self.tagged_values = tagged_values if tagged_values is not None else TaggedValues()
        self.stereotypes = stereotypes if stereotypes is not None else Stereotypes()
        self.is_abstract = is_abstract
        self.parents = Classes()
        self.children = Classes()

    def __str__(self):
        text = 'Class "%s"' % self.name
        text += str(self.attributes)
        text += str(self.operations)
        if self.children:
            text += '\n  Children:' + ''.join('\n    %s' % c.name for c in self.children)
        if self.parents:
            text += '\n  Parents:' + ''.join('\n    %s' % p.name for p in self.parents)
        return text

    @property
    def association_attributes(self):
        """Attributes of the class that represent associations."""
        return self.attributes.association_attributes

    @property
    def colander_tagged_values(self):
        """Tagged values of the class related to colander schemas."""
        return TaggedValues([tv for tv in self.tagged_values if tv.name in ('title', 'description')])

    @property
    def is_view_class(self):
        """Whether the class has the 'view_class' stereotype."""
        return self.stereotypes.has('view_class')

    @property
    def polymorphic_identity(self):
        """Value of the 'polymorphic_identity' tagged value (only for child classes)."""
        if self.parents:
            return self.tagged_values.value('polymorphic_identity', self.name.lower())
        return None

    @property
    def polymorphic_on(self):
        """Value of the 'polymorphic_on' tagged value (only for parent classes)."""
        if self.children:
            return self.tagged_values.value('polymorphic_on', 'tipo')
        return None

    @property
    def related_classes(self):
        """Ids of the classes referenced by generalizations and associations."""
        related = [parent.id for parent in self.parents]
        related.extend(attribute.to_id for attribute in self.association_attributes)
        return related

    @property
    def tablename(self):
        """Value of the 'tablename' tagged value, or the class name in lower case."""
        return self.tagged_values.value('tablename', self.name.lower())

    @property
    def title(self):
        """Display title of the class."""
        return self.tagged_values.value('title', self.name)


class Classes(DictBase):
    """Classes of the model, keyed by id."""

    def __str__(self):
        return '\n\n'.join(str(c) for c in self)

    def by_name(self, name):
        """Class named ``name`` or None."""
        return self.find('name', name)

    def ordered(self):
        """Classes sorted by their references, keeping the original order as much as possible.

        Parents always come before their children (required by the generated
        code). Classes referenced by associations come before the classes that
        reference them whenever possible (some frameworks, like colanderalchemy,
        need it); reference cycles are broken in the original order.
        """
        pending = list(self)
        placed = {}

        def ready(classe, soft):
            dependencies = [p.id for p in classe.parents]
            if soft:
                dependencies += classe.related_classes
            return all(d in placed or d == classe.id or d not in self for d in dependencies)

        while pending:
            chosen = next((c for c in pending if ready(c, soft=True)), None)
            if chosen is None:
                chosen = next((c for c in pending if ready(c, soft=False)), None)
            if chosen is None:
                chosen = pending[0]
                logger.warning('Generalization cycle involving class "%s".', chosen.name)
            pending.remove(chosen)
            placed[chosen.id] = chosen
        return Classes(placed)

    @property
    def child_classes(self):
        """Classes that specialize other classes."""
        return self.filter('parents')

    @property
    def parent_classes(self):
        """Classes that are specialized by other classes."""
        return self.filter('children')

    @property
    def view_classes(self):
        """Classes with the 'view_class' stereotype."""
        return self.filter('is_view_class', True)
