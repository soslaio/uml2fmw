# -*- coding: utf-8 -*-
"""Reader for the proprietary XML export of Visual Paradigm (File > Export > XML).

The element/attribute names used here are the same ones the original
Python 2 implementation of uml2fmw relied on.
"""

import logging

from ..containers import ListBase
from ..models import (Association, AssociationEnd, Attribute, Attributes, Classe, Generalization, Operation,
                      Operations, Parameter, Project, Stereotype, Stereotypes, TaggedValue, TaggedValues,
                      parse_multiplicity)
from ..models.relationships import MANY
from ..utils import parse_bool

logger = logging.getLogger(__name__)

FORMAT_NAME = 'Visual Paradigm XML'

# Elements whose content belongs to a nested element, not to the element being read.
_NESTED = ('ModelChildren', 'Attribute', 'Operation', 'Class')


def is_visual_paradigm(root):
    """Whether ``root`` is the root of a Visual Paradigm XML export."""
    return root.tag == 'Project' and root.find('Models') is not None


def _own_descendants(element, tag):
    """Descendants named ``tag`` that don't belong to a nested attribute/operation/class."""
    for found in element.iter(tag):
        if found is element:
            continue
        ancestor, nested = found.getparent(), False
        while ancestor is not None and ancestor is not element:
            if ancestor.tag in _NESTED:
                nested = True
                break
            ancestor = ancestor.getparent()
        if not nested:
            yield found


def _tagged_value(element):
    attrs = element.attrib
    value = attrs.get('Value')
    if value is None:
        # Tagged values that reference a model element/datatype store its name in a child DataType.
        datatype = next(element.iter('DataType'), None)
        value = datatype.get('Name', '') if datatype is not None else ''
    return TaggedValue(attrs.get('Name', ''), value, attrs.get('Type', ''), id=attrs.get('Id'))


def _tagged_values(elements):
    return TaggedValues(_tagged_value(e) for e in elements if e.get('Name'))


def _stereotypes(elements):
    return Stereotypes(Stereotype(id=e.get('Id') or e.get('Idref'), name=e.get('Name', '')) for e in elements)


def _attribute_type(element, tag='Type'):
    """(type name, type id) of an attribute or parameter; ``tag`` is the child element that may hold the type."""
    if element.get(tag):
        return element.get(tag), None
    type_element = element.find(tag)
    if type_element is not None:
        for child in type_element:
            if isinstance(child.tag, str) and (child.get('Name') or child.get('Idref')):
                return child.get('Name'), child.get('Idref')
    return None, None


def _attribute(element):
    attrs = element.attrib
    attr_type, type_id = _attribute_type(element)
    lower, upper = parse_multiplicity(attrs.get('Multiplicity'))
    return Attribute(
        id=attrs.get('Id') or attrs.get('Name'),
        name=attrs['Name'],
        attr_type=attr_type,
        type_id=type_id,
        tagged_values=_tagged_values(element.iter('TaggedValue')),
        stereotypes=_stereotypes(element.iter('Stereotype')),
        lower=lower,
        upper=upper,
        default=attrs.get('InitialValue') or None,
        documentation=attrs.get('Documentation_plain', ''),
        is_static=attrs.get('Scope') == 'classifier',
        aggregation='composite' if attrs.get('Aggregation', '').lower().startswith('composite') else 'none',
    )


def _parameter(element, number):
    attrs = element.attrib
    attr_type, type_id = _attribute_type(element)
    lower, upper = parse_multiplicity(attrs.get('Multiplicity'))
    return Parameter(name=attrs.get('Name') or 'arg%d' % number, attr_type=attr_type, type_id=type_id,
                     lower=lower, upper=upper, documentation=attrs.get('Documentation_plain', ''))


def _operation(element):
    attrs = element.attrib
    parameters = ListBase(_parameter(p, number) for number, p in enumerate(
        (p for p in element.iter('Parameter') if p.get('Name') or p.get('Type') or p.find('Type') is not None), 1))
    return_name, return_id = _attribute_type(element, 'ReturnType')
    return_type = None
    if return_name and return_name.lower() != 'void':
        lower, upper = parse_multiplicity(attrs.get('ReturnTypeMultiplicity'))
        return_type = Parameter(name='return', attr_type=return_name, type_id=return_id, lower=lower, upper=upper,
                                direction='return')
    return Operation(
        id=attrs.get('Id') or attrs['Name'],
        name=attrs['Name'],
        parameters=parameters,
        return_type=return_type,
        visibility=attrs.get('Visibility', 'public'),
        is_static=attrs.get('Scope') == 'classifier',
        is_abstract=bool(parse_bool(attrs.get('Abstract', 'false'))),
        documentation=attrs.get('Documentation_plain', ''),
    )


def _resolve_class_types(classes):
    """Mark the parameter and return types that name a class of the model (the export gives only names or ids)."""
    by_id = dict((c.id, c) for c in classes)
    by_name = dict((c.name, c) for c in classes)
    for classe in classes:
        for operation in classe.operations:
            for item in list(operation.parameters) + [operation.return_type]:
                if item is None:
                    continue
                target = by_id.get(item.type_id) or by_name.get(item.attr_type)
                if target is not None:
                    item.type_id, item.type_kind = target.id, 'class'


def _classe(element):
    attrs = element.attrib
    attributes = Attributes()
    for xml_attribute in element.iter('Attribute'):
        if xml_attribute.get('Name'):  # skip references (Idref only)
            attributes.add(_attribute(xml_attribute))
    operations = Operations(_operation(o) for o in element.iter('Operation') if o.get('Name'))

    # Class tagged values are limited to the class' own <TaggedValues> element.
    xml_tagged_values = element.find('TaggedValues')
    tagged_values = (_tagged_values(xml_tagged_values.iter('TaggedValue'))
                     if xml_tagged_values is not None else TaggedValues())

    return Classe(
        id=attrs['Id'],
        name=attrs.get('Name', ''),
        attributes=attributes,
        tagged_values=tagged_values,
        stereotypes=_stereotypes(_own_descendants(element, 'Stereotype')),
        is_abstract=bool(parse_bool(attrs.get('Abstract', 'false'))),
        documentation=attrs.get('Documentation_plain', ''),
        operations=operations,
    )


def _association_end(element, end_tag, class_id, default):
    """End of an association, reading the multiplicity from <FromEnd>/<ToEnd> when present."""
    end = element.find('%s/AssociationEnd' % end_tag)
    lower, upper = default
    aggregation = 'none'
    if end is not None:
        lower, upper = parse_multiplicity(end.get('Multiplicity'), default)
        if end.get('AggregationKind', '').lower().startswith('compos'):
            aggregation = 'composite'
    return AssociationEnd(class_id, lower=lower, upper=upper, aggregation=aggregation)


def read(root, path=None):
    """Build a :class:`Project` from the root element of a Visual Paradigm XML export."""
    models = root.find('Models')
    classes = [_classe(e) for e in models.findall('Class') if e.get('Id')]
    if not classes:
        logger.info('No class found in the model.')
    _resolve_class_types(classes)

    generalizations, associations = [], []
    container = models.find('ModelRelationshipContainer')
    if container is not None:
        # Elements without 'Id' are references to the relationship, not its definition.
        for element in container.iter('Generalization'):
            if element.get('Id'):
                generalizations.append(Generalization(element.get('Id'), element.get('From'), element.get('To')))

        for element in container.iter('Association'):
            if not element.get('Id'):
                continue
            logger.debug('Association XML attributes: %s', dict(element.attrib))
            name = element.get('Name', '')
            source = _association_end(element, 'FromEnd', element.get('EndRelationshipFromMetaModelElement'),
                                      (0, MANY))
            target = _association_end(element, 'ToEnd', element.get('EndRelationshipToMetaModelElement'), (1, 1))
            # The association name is the name of the attribute created in the source class.
            target.name = name
            associations.append(Association(
                element.get('Id'), source, target, name=name,
                tagged_values=_tagged_values(element.iter('TaggedValue')),
                stereotypes=_stereotypes(element.iter('Stereotype'))))

    return Project(
        name=root.get('Name', 'project'),
        author=root.get('Author', ''),
        classes=classes,
        associations=associations,
        generalizations=generalizations,
        source_format=FORMAT_NAME,
    )
