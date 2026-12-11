# -*- coding: utf-8 -*-
"""The UML project: classes, relationships and enumerations."""

import logging

from ..utils import package_name, snake_case
from .attributes import AssociationAttribute, Attributes
from .base import Base
from .classes import Classes
from .enumerations import Enumerations
from .relationships import MANY, Association, AssociationEnd, Associations, Generalizations
from .tagged_values import TaggedValues

logger = logging.getLogger(__name__)


class Project(Base):
    """A UML project, independent of the file format it was read from.

    Readers only need to build the classes (with their own attributes),
    associations, generalizations and enumerations; the project links them:

    * fills ``parents``/``children`` of the classes from the generalizations;
    * turns attributes typed by classes into (implicit) associations;
    * adds an association attribute to the source class of each association;
    * orders the classes so parents come before children.
    """

    def __init__(self, name, classes, associations=None, generalizations=None, enumerations=None,
                 author='', documentation='', tagged_values=None, source_format=''):
        super(Project, self).__init__(id=name, name=name, documentation=documentation)
        self.author = author or ''
        self.source_format = source_format
        self.package_name = None  # name chosen by the user for the generated project (see ``package``)
        self.tagged_values = tagged_values if tagged_values is not None else TaggedValues()
        self.classes = classes if isinstance(classes, Classes) else Classes(classes)
        self.associations = associations if isinstance(associations, Associations) else Associations(associations)
        self.generalizations = (generalizations if isinstance(generalizations, Generalizations)
                                else Generalizations(generalizations))
        self.enumerations = enumerations if isinstance(enumerations, Enumerations) else Enumerations(enumerations)
        self._link()

    @classmethod
    def from_file(cls, path, diagram=None):
        """Read a project from an XMI file, a Visual Paradigm XML export or a Markdown file with Mermaid diagrams.

        ``diagram`` chooses the class diagram of a Markdown file with several (position or title).
        """
        from ..readers import load_project
        return load_project(path, diagram=diagram)

    # Backwards compatible name.
    from_xml = from_file

    @property
    def package(self):
        """Name of the generated Python package: the chosen ``package_name``, else derived from the model name."""
        return self.package_name or package_name(self.name)

    # ------------------------------------------------------------------ linking
    def _link(self):
        self._link_generalizations()
        self._link_class_typed_attributes()
        self._link_associations()
        # View classes come last, as they usually depend on the others; parents before children.
        regular = [c for c in self.classes if not c.is_view_class]
        views = [c for c in self.classes if c.is_view_class]
        self.classes = Classes(regular + views).ordered()

    def _link_generalizations(self):
        for gen in list(self.generalizations):
            parent, child = self.classes.get(gen.parent_id), self.classes.get(gen.child_id)
            if parent is None or child is None or parent is child:
                logger.warning('Ignoring generalization "%s": class not found in the model.', gen.id)
                continue
            child.parents.add(parent)
            parent.children.add(child)

    def _resolve_class_type(self, attribute):
        """Class referenced by the attribute type, if any."""
        if attribute.type_kind in ('enumeration', 'datatype'):
            return None
        if attribute.type_id is not None and attribute.type_id in self.classes:
            return self.classes[attribute.type_id]
        if attribute.type_id is None and attribute.attr_type:
            return self.classes.by_name(attribute.attr_type)
        return None

    def _link_class_typed_attributes(self):
        """Attributes typed by a class of the model become directed associations."""
        for classe in self.classes:
            attributes = Attributes()
            for attribute in classe.attributes:
                target = None if attribute.is_association_attribute else self._resolve_class_type(attribute)
                if target is None:
                    if attribute.stereotypes.has('association_attribute') and not attribute.is_association_attribute:
                        logger.warning('Attribute "%s.%s" has the "association_attribute" stereotype, but its '
                                       'type "%s" is not a class of the model.',
                                       classe.name, attribute.name, attribute.attr_type)
                    attributes.add(attribute)
                    continue
                # The opposite (owner) end isn't modelled: a part belongs to a single whole, otherwise
                # any number of owners may reference the same target.
                composite = attribute.aggregation == 'composite'
                source = AssociationEnd(classe.id, lower=1 if composite else 0, upper=1 if composite else MANY)
                target_end = AssociationEnd(target.id, name=attribute.name, id=attribute.id, lower=attribute.lower,
                                            upper=attribute.upper, aggregation=attribute.aggregation,
                                            navigable=True, tagged_values=attribute.tagged_values,
                                            documentation=attribute.documentation)
                association = Association('%s-association' % attribute.id, source, target_end, implicit=True,
                                          stereotypes=attribute.stereotypes)
                self.associations.add(association)
                attributes.add(AssociationAttribute(association, attribute.name, id=attribute.id))
            classe.attributes = attributes

    def _link_associations(self):
        for association in list(self.associations):
            if association.implicit:
                continue
            source = self.classes.get(association.from_id)
            target = self.classes.get(association.to_id)
            if source is None or target is None:
                logger.warning('Ignoring association "%s": class not found in the model.',
                               association.name or association.id)
                self.associations.remove(association.id)
                continue
            name = association.target.name or association.name or snake_case(target.name)
            source.attributes.add(AssociationAttribute(association, name))
