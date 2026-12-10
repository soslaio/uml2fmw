# -*- coding: utf-8 -*-
"""Format-independent representation of a UML class model."""

from .attributes import AssociationAttribute, Attribute, Attributes
from .classes import Classe, Classes
from .enumerations import Enumeration, EnumerationLiteral, Enumerations
from .operations import Operation, Operations, Parameter
from .project import Project
from .relationships import (MANY, Association, AssociationEnd, Associations, Generalization, Generalizations,
                            parse_multiplicity)
from .stereotypes import Stereotype, Stereotypes
from .tagged_values import TaggedValue, TaggedValues

__all__ = [
    'Association', 'AssociationAttribute', 'AssociationEnd', 'Associations', 'Attribute', 'Attributes', 'Classe',
    'Classes', 'Enumeration', 'EnumerationLiteral', 'Enumerations', 'Generalization', 'Generalizations', 'MANY',
    'Operation', 'Operations', 'Parameter', 'Project', 'Stereotype', 'Stereotypes', 'TaggedValue', 'TaggedValues',
    'parse_multiplicity',
]
