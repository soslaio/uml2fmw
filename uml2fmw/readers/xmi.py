# -*- coding: utf-8 -*-
"""Reader for OMG XMI 2.x files containing UML 2.x class models.

The reader is namespace-agnostic and tolerant of the variations found in the
exports of the usual tools (Eclipse Papyrus / Eclipse UML2 ``.uml`` files,
Enterprise Architect, MagicDraw/Cameo, StarUML, Visual Paradigm's XMI export).
Only the parts of the model needed to generate code are read:

* classes (``uml:Class``) with their attributes (``ownedAttribute``) and operations (``ownedOperation``),
  generalizations, abstractness and comments;
* binary associations (``uml:Association``), with multiplicities,
  navigability, role names and aggregation kind;
* association classes (``uml:AssociationClass``), read as a class linked
  to each participant;
* enumerations (``uml:Enumeration``) and primitive/data types;
* stereotypes and tagged values, both as standard stereotype applications
  (``<profile:Stereotype base_Class="..." tag="value"/>``) and as tags inside
  ``xmi:Extension`` elements (e.g. Enterprise Architect).

XMI 1.x files (UML 1.x, e.g. ArgoUML) use a different metamodel and are not
supported.
"""

import logging
import os
import re
from collections import defaultdict

from ..containers import ListBase
from ..models import (Association, AssociationEnd, Attribute, Attributes, Classe, Enumeration, EnumerationLiteral,
                      Generalization, Operation, Operations, Parameter, Project, Stereotype, Stereotypes, TaggedValue,
                      TaggedValues)
from ..models.relationships import MANY
from ..utils import parse_bool, snake_case

logger = logging.getLogger(__name__)

FORMAT_NAME = 'XMI 2.x'

CLASS_TYPES = ('Class', 'AssociationClass')
ASSOCIATION_TYPES = ('Association', 'AssociationClass')
# Subtrees that never contain elements of the user model.
SKIPPED_TYPES = ('Profile', 'Stereotype')
# Names of primitive types in the EMF Ecore library ('EString' -> 'String').
ECORE_TYPE = re.compile(r'^E(String|Int|Integer|Long|Short|Byte|Boolean|Double|Float|Char|Date|BigDecimal|'
                        r'BigInteger|ByteArray|JavaObject)$')
# Enterprise Architect ids of built-in types: 'EAJava_int', 'EAnone_String'.
EA_TYPE = re.compile(r'^EA[A-Za-z]*_(\w+)$')


class UnsupportedXmiError(ValueError):
    """The file is XMI, but not a version/dialect this reader understands."""


def _split(name):
    """'{uri}local' -> (uri, local)."""
    if isinstance(name, str) and name.startswith('{'):
        uri, local = name[1:].split('}', 1)
        return uri, local
    return '', name


def local_name(name):
    """Local part of a tag/attribute name or QName value ('{ns}a', 'uml:a' -> 'a')."""
    return _split(name)[1].split(':')[-1]


def _is_xmi_uri(uri):
    return 'XMI' in uri


def is_xmi(root):
    """Whether ``root`` looks like the root of an XMI document."""
    uri, local = _split(root.tag)
    if _is_xmi_uri(uri) or local == 'XMI':
        return True
    return any(_is_xmi_uri(u) for u in (root.nsmap or {}).values())


def xmi_attr(element, name):
    """Value of the XMI attribute ``name`` (xmi:id, xmi:type, xmi:idref...) of ``element``."""
    for key, value in element.attrib.items():
        uri, local = _split(key)
        if local == name and _is_xmi_uri(uri):
            return value
    # XMI 1.x style attributes ('xmi.id').
    return element.get('xmi.' + name)


def _children(element, name):
    """Direct children whose local tag name is ``name``."""
    return [c for c in element if isinstance(c.tag, str) and local_name(c.tag) == name]


def _child(element, name):
    children = _children(element, name)
    return children[0] if children else None


class XmiReader(object):
    """Builds a :class:`~uml2fmw.models.Project` from the root element of an XMI document."""

    def __init__(self, root, path=None):
        self.root = root
        self.path = path
        self._check_version()
        self.by_id = {}
        for element in root.iter():
            if isinstance(element.tag, str):
                element_id = xmi_attr(element, 'id')
                if element_id:
                    self.by_id.setdefault(element_id, element)
        self.stereotypes = defaultdict(list)
        self.tagged_values = defaultdict(TaggedValues)
        self.documentation = defaultdict(list)
        self._read_stereotype_applications()
        self._read_extensions()
        self._read_comments()

    # ----------------------------------------------------------------- helpers
    def _check_version(self):
        if local_name(self.root.tag) == 'XMI' and self.root.get('xmi.version'):
            raise UnsupportedXmiError(
                'XMI %s (UML 1.x) is not supported. Export the model as XMI 2.x / UML 2.x.'
                % self.root.get('xmi.version'))

    def uml_type(self, element):
        """UML metaclass of an element ('Class', 'Property', ...)."""
        xmi_type = xmi_attr(element, 'type')
        if xmi_type:
            return local_name(xmi_type)
        uri, local = _split(element.tag)
        if 'UML' in uri.upper() and not _is_xmi_uri(uri):
            return local  # <uml:Model>, <uml:Package>
        return None

    def _is_extension(self, element):
        uri, local = _split(element.tag)
        return _is_xmi_uri(uri) and local in ('Extension', 'Documentation')

    def _idref(self, element, attribute):
        """Id referenced by ``attribute`` or by a child element of the same name."""
        value = element.get(attribute)
        if value:
            return value.split()[0]
        child = _child(element, attribute)
        if child is not None:
            return xmi_attr(child, 'idref') or self._href_fragment(child)
        return None

    @staticmethod
    def _href_fragment(element):
        href = element.get('href')
        return href.rsplit('#', 1)[-1] if href else None

    def _text(self, element, name):
        """Value of attribute ``name`` or text of the child element ``name``."""
        if element.get(name) is not None:
            return element.get(name)
        child = _child(element, name)
        return (child.text or '') if child is not None else None

    # ------------------------------------------------- stereotypes/tagged values
    def _read_stereotype_applications(self):
        """Standard stereotype applications: <profile:Name base_Class="id" tag="value"/>."""
        for element in self.root.iter():
            if not isinstance(element.tag, str):
                continue
            targets = []
            for key, value in element.attrib.items():
                if local_name(key).startswith('base_'):
                    targets.extend(v for v in value.split() if v in self.by_id)
            base_children = [c for c in element if isinstance(c.tag, str) and local_name(c.tag).startswith('base_')]
            for child in base_children:
                ref = xmi_attr(child, 'idref')
                if ref in self.by_id:
                    targets.append(ref)
            if not targets:
                continue

            name = local_name(element.tag)
            values = TaggedValues()
            for key, value in element.attrib.items():
                uri, attr = _split(key)
                if _is_xmi_uri(uri) or attr.startswith('base_') or attr == 'href':
                    continue
                values.add(TaggedValue(attr, value))
            # Multi-valued or element-valued properties are serialized as child elements.
            multi = defaultdict(list)
            for child in element:
                if isinstance(child.tag, str) and child not in base_children and child.text and child.text.strip():
                    multi[local_name(child.tag)].append(child.text.strip())
            for attr, texts in multi.items():
                values.add(TaggedValue(attr, ', '.join(texts)))

            for target in targets:
                self.stereotypes[target].append(Stereotype(id=xmi_attr(element, 'id'), name=name))
                for tagged_value in values:
                    self.tagged_values[target].add(tagged_value)

    def _read_extensions(self):
        """Tool-specific tags inside xmi:Extension (e.g. Enterprise Architect '<tags><tag .../></tags>')."""
        for extension in self.root.iter():
            if not (isinstance(extension.tag, str) and self._is_extension(extension)):
                continue
            parent = extension.getparent()
            default_owner = xmi_attr(parent, 'id') if parent is not None else None
            for element in extension.iter():
                if not isinstance(element.tag, str) or element is extension:
                    continue
                tag = local_name(element.tag)
                owner = element.get('modelElement') or self._extension_owner(element, extension) or default_owner
                if owner is None:
                    continue
                if tag in ('tag', 'taggedValue', 'TaggedValue'):
                    name = element.get('name') or element.get('tag') or element.get('key')
                    if name:
                        value = (element.get('value') or '').split('#NOTES#')[0]
                        self.tagged_values[owner].add(TaggedValue(name, value, id=xmi_attr(element, 'id')))
                elif tag == 'properties':
                    if element.get('stereotype'):
                        for name in element.get('stereotype').split(','):
                            if not any(s.name == name.strip() for s in self.stereotypes[owner]):
                                self.stereotypes[owner].append(Stereotype(name=name.strip()))
                    if element.get('documentation'):
                        self.documentation[owner].append(element.get('documentation'))
                elif tag == 'documentation' and element.get('value'):
                    self.documentation[owner].append(element.get('value'))

    @staticmethod
    def _extension_owner(element, extension):
        """Id referenced by the closest 'xmi:idref' ancestor inside the extension."""
        current = element
        while current is not None and current is not extension:
            ref = xmi_attr(current, 'idref')
            if ref:
                return ref
            current = current.getparent()
        return None

    def _read_comments(self):
        """ownedComment elements document their annotated elements (or their owner)."""
        for element in self.root.iter():
            if not (isinstance(element.tag, str) and local_name(element.tag) == 'ownedComment'):
                continue
            body = (self._text(element, 'body') or '').strip()
            if not body:
                continue
            annotated = (element.get('annotatedElement') or '').split()
            annotated += [xmi_attr(c, 'idref') for c in _children(element, 'annotatedElement')]
            annotated = [a for a in annotated if a]
            if not annotated and element.getparent() is not None:
                annotated = [xmi_attr(element.getparent(), 'id')]
            for target in annotated:
                if target:
                    self.documentation[target].append(body)

    def _stereotypes_of(self, element_id):
        return Stereotypes(self.stereotypes.get(element_id, []))

    def _tagged_values_of(self, element_id):
        return TaggedValues(self.tagged_values[element_id]) if element_id in self.tagged_values \
            else TaggedValues()

    def _documentation_of(self, element_id):
        return '\n\n'.join(self.documentation.get(element_id, []))

    # ------------------------------------------------------------------ model
    def _model_element(self):
        for element in self.root.iter():
            if isinstance(element.tag, str) and self.uml_type(element) == 'Model':
                return element
        return self.root

    def _walk(self, element):
        """Model elements with an xmi:id, skipping extensions and profiles."""
        for child in element:
            if not isinstance(child.tag, str) or self._is_extension(child):
                continue
            if self.uml_type(child) in SKIPPED_TYPES:
                continue
            if xmi_attr(child, 'id'):
                yield child
            for descendant in self._walk(child):
                yield descendant

    def read(self):
        model = self._model_element()
        elements = list(self._walk(model))
        class_elements = [e for e in elements if self.uml_type(e) in CLASS_TYPES]
        association_elements = [e for e in elements if self.uml_type(e) in ASSOCIATION_TYPES]
        enumeration_elements = [e for e in elements if self.uml_type(e) == 'Enumeration']

        self.member_ends = {}
        for element in association_elements:
            for end_id in self._member_end_ids(element):
                self.member_ends[end_id] = element

        classes = [self._classe(e) for e in class_elements]
        class_ids = set(c.id for c in classes)
        enumerations = [self._enumeration(e) for e in enumeration_elements]

        generalizations = []
        for element in class_elements:
            generalizations.extend(self._generalizations(element))

        associations = []
        for element in association_elements:
            if self.uml_type(element) == 'AssociationClass':
                associations.extend(self._association_class_links(element, class_ids))
            else:
                association = self._association(element, class_ids)
                if association is not None:
                    associations.append(association)

        model_id = xmi_attr(model, 'id')
        tagged_values = self._tagged_values_of(model_id)
        # Tools such as Enterprise Architect put the whole model in one package: its tagged values
        # (e.g. "roles") are the model's.
        packages = [child for child in model if isinstance(child.tag, str)
                    and local_name(child.tag) == 'packagedElement' and self.uml_type(child) == 'Package']
        if len(packages) == 1:
            for tagged_value in self._tagged_values_of(xmi_attr(packages[0], 'id')).values():
                if tagged_values.get(tagged_value.name) is None:
                    tagged_values.add(tagged_value)
        name = model.get('name') or (os.path.splitext(os.path.basename(self.path))[0] if self.path else 'project')
        return Project(
            name=name,
            author=tagged_values.value('author', ''),
            documentation=self._documentation_of(model_id),
            tagged_values=tagged_values,
            classes=classes,
            associations=associations,
            generalizations=generalizations,
            enumerations=enumerations,
            source_format=FORMAT_NAME,
        )

    # ---------------------------------------------------------------- classes
    def _classe(self, element):
        class_id = xmi_attr(element, 'id')
        attributes = Attributes()
        for prop in _children(element, 'ownedAttribute'):
            prop_type = self.uml_type(prop)
            prop_id = xmi_attr(prop, 'id')
            if prop_type not in (None, 'Property') or not prop.get('name'):
                continue
            # Association ends are handled with their associations.
            if prop.get('association') or prop_id in self.member_ends:
                continue
            attributes.add(self._attribute(prop))
        operations = Operations(self._operation(operation) for operation in _children(element, 'ownedOperation')
                                if operation.get('name'))
        return Classe(
            id=class_id,
            name=element.get('name', ''),
            attributes=attributes,
            tagged_values=self._tagged_values_of(class_id),
            stereotypes=self._stereotypes_of(class_id),
            is_abstract=bool(parse_bool(element.get('isAbstract', 'false'))),
            documentation=self._documentation_of(class_id),
            operations=operations,
        )

    def _generalizations(self, element):
        child_id = xmi_attr(element, 'id')
        for gen in _children(element, 'generalization'):
            parent_id = self._idref(gen, 'general')
            if parent_id:
                yield Generalization(xmi_attr(gen, 'id') or '%s->%s' % (child_id, parent_id), parent_id, child_id)

    def _enumeration(self, element):
        literals = [EnumerationLiteral(id=xmi_attr(lit, 'id'), name=lit.get('name', ''),
                                       documentation=self._documentation_of(xmi_attr(lit, 'id')))
                    for lit in _children(element, 'ownedLiteral') if lit.get('name')]
        enum_id = xmi_attr(element, 'id')
        return Enumeration(enum_id, element.get('name', ''), literals, documentation=self._documentation_of(enum_id))

    # ------------------------------------------------------------- operations
    def _operation(self, element):
        operation_id = xmi_attr(element, 'id') or element.get('name')
        parameters, return_type = ListBase(), None
        for number, parameter in enumerate(_children(element, 'ownedParameter'), 1):
            direction = parameter.get('direction', 'in')
            type_name, type_id, type_kind = self._type_of(parameter)
            lower, upper = self._multiplicity(parameter)
            item = Parameter(name=parameter.get('name') or ('return' if direction == 'return' else 'arg%d' % number),
                             attr_type=type_name, type_id=type_id, type_kind=type_kind, lower=lower, upper=upper,
                             direction=direction)
            if direction == 'return':
                return_type = return_type or item
            else:
                parameters.append(item)
        return Operation(
            id=operation_id,
            name=element.get('name'),
            parameters=parameters,
            return_type=return_type,
            visibility=element.get('visibility', 'public'),
            is_static=bool(parse_bool(element.get('isStatic', 'false'))),
            is_abstract=bool(parse_bool(element.get('isAbstract', 'false'))),
            documentation=self._documentation_of(operation_id),
        )

    # ------------------------------------------------------------- attributes
    def _attribute(self, prop):
        prop_id = xmi_attr(prop, 'id') or prop.get('name')
        type_name, type_id, type_kind = self._type_of(prop)
        lower, upper = self._multiplicity(prop)
        default, default_literal = self._default(prop)
        return Attribute(
            id=prop_id,
            name=prop.get('name'),
            attr_type=type_name,
            type_id=type_id,
            type_kind=type_kind,
            tagged_values=self._tagged_values_of(prop_id),
            stereotypes=self._stereotypes_of(prop_id),
            lower=lower,
            upper=upper,
            default=default,
            default_literal=default_literal,
            documentation=self._documentation_of(prop_id),
            is_static=bool(parse_bool(prop.get('isStatic', 'false'))),
            is_derived=bool(parse_bool(prop.get('isDerived', 'false'))),
            is_id=bool(parse_bool(prop.get('isID', 'false'))),
            aggregation=prop.get('aggregation', 'none'),
        )

    def _type_of(self, prop):
        """(type name, type id, type kind) of a property."""
        ref = prop.get('type')
        type_child = _child(prop, 'type')
        if not ref and type_child is not None:
            ref = xmi_attr(type_child, 'idref')
        if ref:
            referenced = self.by_id.get(ref)
            if referenced is not None:
                return self._describe_type(referenced, ref)
            # Not an element of this document: tools like StarUML write the type name,
            # Enterprise Architect uses ids such as 'EAJava_int'.
            match = EA_TYPE.match(ref)
            return (match.group(1) if match else ref), None, 'primitive'
        if type_child is not None and type_child.get('href'):
            # Types from libraries: '...PrimitiveTypes.xmi#String', '...Ecore...#EString'.
            path_element = next((e for e in type_child.iter() if e.get('referentPath')), None)
            if path_element is not None:  # MagicDraw: href fragments are opaque ids
                return path_element.get('referentPath').split('::')[-1], None, 'primitive'
            href = type_child.get('href')
            name = href.rsplit('#', 1)[-1]
            if 'ecore' in href.lower() and ECORE_TYPE.match(name):
                name = name[1:]
            return name, None, 'primitive'
        return None, None, None

    def _describe_type(self, element, element_id):
        kind = self.uml_type(element)
        name = element.get('name') or element_id
        if kind in CLASS_TYPES:
            return name, element_id, 'class'
        if kind == 'Enumeration':
            return name, element_id, 'enumeration'
        if kind == 'DataType' and _children(element, 'ownedAttribute'):
            return name, element_id, 'datatype'
        return name, None, 'primitive'

    def _bound(self, prop, which, default):
        child = _child(prop, which + 'Value')
        if child is not None:
            value = child.get('value')
            if value is None:
                # Eclipse UML2 omits value="0" (the default of LiteralInteger/LiteralUnlimitedNatural).
                if self.uml_type(child) in ('LiteralInteger', 'LiteralUnlimitedNatural'):
                    return 0
                return default
        else:
            value = prop.get(which)  # UML 2.0 style: <ownedAttribute lower="0" upper="-1"/>
            if value is None:
                return default
        value = value.strip()
        if value in ('*', '-1'):
            return MANY
        try:
            return int(value)
        except ValueError:
            return default

    def _multiplicity(self, prop):
        lower = self._bound(prop, 'lower', 1)
        upper = self._bound(prop, 'upper', 1)
        if lower is MANY:
            lower = 0
        return lower, upper

    def _default(self, prop):
        """(default value as text, enumeration literal name) of a property."""
        child = _child(prop, 'defaultValue')
        if child is None:
            return prop.get('default'), None
        kind = self.uml_type(child)
        if kind == 'InstanceValue':
            literal = self.by_id.get(self._idref(child, 'instance') or '')
            return None, literal.get('name') if literal is not None else None
        if kind in ('LiteralNull', 'OpaqueExpression', 'Expression'):
            # Expressions are language-specific and can't be translated safely.
            if kind != 'LiteralNull':
                logger.debug('Ignoring default expression of attribute "%s".', prop.get('name'))
            return None, None
        value = child.get('value')
        if value is None:
            value = {'LiteralBoolean': 'false', 'LiteralInteger': '0', 'LiteralReal': '0',
                     'LiteralUnlimitedNatural': '0'}.get(kind)
        return value, None

    # ----------------------------------------------------------- associations
    def _member_end_ids(self, element):
        ids = (element.get('memberEnd') or '').split()
        ids += [xmi_attr(c, 'idref') for c in _children(element, 'memberEnd') if xmi_attr(c, 'idref')]
        if not ids:
            ids = [xmi_attr(c, 'id') for c in _children(element, 'ownedEnd') if xmi_attr(c, 'id')]
        return ids

    def _end(self, prop, association_element, navigable_owned):
        prop_id = xmi_attr(prop, 'id')
        type_name, type_id, type_kind = self._type_of(prop)
        lower, upper = self._multiplicity(prop)
        owned_by_class = local_name(prop.tag) == 'ownedAttribute' and prop.getparent() is not association_element
        navigable = (owned_by_class or prop_id in navigable_owned
                     or bool(parse_bool(prop.get('isNavigable', 'false'))))
        return AssociationEnd(type_id, name=prop.get('name', ''), id=prop_id, lower=lower, upper=upper,
                              aggregation=prop.get('aggregation', 'none'), navigable=navigable,
                              tagged_values=self._tagged_values_of(prop_id),
                              documentation=self._documentation_of(prop_id))

    def _ends(self, element):
        ends = [self.by_id.get(end_id) for end_id in self._member_end_ids(element)]
        if any(end is None for end in ends):
            logger.warning('Association "%s" references ends outside the document; ignored.',
                           element.get('name') or xmi_attr(element, 'id'))
            return None
        navigable_owned = set((element.get('navigableOwnedEnd') or '').split())
        navigable_owned.update(xmi_attr(c, 'idref') for c in _children(element, 'navigableOwnedEnd'))
        return [self._end(end, element, navigable_owned) for end in ends]

    def _association(self, element, class_ids):
        association_id = xmi_attr(element, 'id')
        ends = self._ends(element)
        if ends is None:
            return None
        if len(ends) != 2:
            logger.warning('Association "%s" has %d ends; only binary associations are supported.',
                           element.get('name') or association_id, len(ends))
            return None
        if any(end.class_id not in class_ids for end in ends):
            logger.warning('Association "%s" links elements that are not classes; ignored.',
                           element.get('name') or association_id)
            return None

        # Navigation goes towards the navigable end; if both (or none) are navigable,
        # the first member end is the source one.
        navigable = [end for end in ends if end.navigable]
        if len(navigable) == 1:
            target = navigable[0]
            source = ends[1] if target is ends[0] else ends[0]
        else:
            source, target = ends
        return Association(association_id, source, target, name=element.get('name', ''),
                           tagged_values=self._tagged_values_of(association_id),
                           stereotypes=self._stereotypes_of(association_id),
                           documentation=self._documentation_of(association_id))

    def _association_class_links(self, element, class_ids):
        """An association class becomes a class with a mandatory reference to each participant."""
        class_id = xmi_attr(element, 'id')
        ends = self._ends(element) or []
        links = []
        for end in ends:
            if end.class_id not in class_ids:
                continue
            source = AssociationEnd(class_id, lower=0, upper=MANY)
            target = AssociationEnd(end.class_id, name=end.name or snake_case(self.by_id[end.class_id].get('name')),
                                    id='%s-%s' % (class_id, end.id), lower=1, upper=1, navigable=True,
                                    tagged_values=end.tagged_values)
            links.append(Association('%s-%s' % (class_id, end.id), source, target))
        return links


def read(root, path=None):
    """Build a :class:`Project` from the root element of an XMI 2.x document."""
    return XmiReader(root, path).read()
