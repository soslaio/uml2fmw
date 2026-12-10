# -*- coding: utf-8 -*-
"""Build the example UML models in ``examples/`` and their index (``examples/README.md``).

The models are described once, in a compact notation (see ``EXAMPLES`` below),
and written in the dialect chosen for each one: Eclipse Papyrus XMI (``.uml``),
Enterprise Architect XMI (``.xmi``) or Visual Paradigm XML (``.xml``).

The index is built from what uml2fmw *reads* from every file in ``examples/``
(including hand-written ones such as ``library.uml``), with a Mermaid class
diagram per model. :func:`markdown_model` writes the same model as a Markdown file that uml2fmw can read back
(a diagram plus a ``yaml uml2fmw`` metadata block); the tests use it to check that nothing is lost.

Usage::

    python tools/build_examples.py          # write the files
    python tools/build_examples.py --check  # fail if the files are not up to date
"""

import argparse
import os
import re
import sys
from xml.sax.saxutils import escape, quoteattr

import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXAMPLES_DIR = os.path.join(ROOT, 'examples')
sys.path.insert(0, ROOT)

from uml2fmw.mapping.schema import MAX_LENGTH_FIELDS, TYPE_MAP, Schema, normalize_type  # noqa: E402
from uml2fmw.readers import load_project  # noqa: E402

UML_TYPES = ('String', 'Integer', 'Boolean', 'Real', 'UnlimitedNatural')


# =============================================================== notation
class A(object):
    """Attribute: A('title', 'String', '0..1', default='x', tags={'max_length': 200}, doc='...')."""

    def __init__(self, name, type_, mult='1', default=None, tags=None, doc='', is_id=False, stereotypes=()):
        self.name, self.type, self.mult, self.default = name, type_, mult, default
        self.tags, self.doc, self.is_id, self.stereotypes = dict(tags or {}), doc, is_id, tuple(stereotypes)


class C(object):
    """Class: C('Book', [attributes], parent='Work', abstract=False, doc='...', tags={...}, stereotypes=()).

    ``ops`` are operations, written only in the Visual Paradigm dialect: ``('confirm', [('by', 'String')], 'Boolean')``.
    """

    def __init__(self, name, attrs=(), parent=None, abstract=False, doc='', tags=None, stereotypes=(), ops=()):
        self.name, self.attrs, self.parent, self.abstract, self.ops = name, list(attrs), parent, abstract, list(ops)
        self.doc, self.tags, self.stereotypes = doc, dict(tags or {}), tuple(stereotypes)


class E(object):
    """Enumeration: E('Status', ['open', 'closed'])."""

    def __init__(self, name, literals, doc=''):
        self.name, self.literals, self.doc = name, list(literals), doc


class R(object):
    """Binary association navigated from ``source`` to ``target``.

    Each end is (class, role, multiplicity). ``composite=True`` makes the source the whole and the target
    the part; ``both=True`` makes the source end navigable too.
    """

    def __init__(self, source, target, name='', composite=False, both=False, tags=None):
        self.source, self.target, self.name = source, target, name
        self.composite, self.both, self.tags = composite, both, dict(tags or {})


class AC(object):
    """Association class: AC('Enrollment', [attributes], ('Student', 'student', '*'), ('Course', 'course', '*'))."""

    def __init__(self, name, attrs, end1, end2, doc=''):
        self.name, self.attrs, self.end1, self.end2, self.doc = name, list(attrs), end1, end2, doc


class M(object):
    """Model: M('ecommerce_store', 'Online Store', 'ea', 'description', enums, classes, relations, summary)."""

    def __init__(self, file, name, dialect, doc, enums, classes, relations, summary, association_classes=(),
                 tags=None):
        self.file, self.name, self.dialect, self.doc = file, name, dialect, doc
        self.enums, self.classes, self.relations = enums, classes, relations
        self.summary, self.association_classes = summary, list(association_classes)
        self.tags = dict(tags or {})  # model tagged values (e.g. roles); not in the Visual Paradigm dialect
        if self.tags and dialect == 'vp':
            raise ValueError('%s: model tagged values are not written in the Visual Paradigm dialect' % file)


def bounds(mult):
    """'0..1' -> (0, 1); '*' -> (0, None); '1..*' -> (1, None); '1' -> (1, 1)."""
    if mult == '*':
        return 0, None
    if '..' in mult:
        lower, upper = mult.split('..')
        return int(lower), None if upper == '*' else int(upper)
    return int(mult), int(mult)


def ident(*parts):
    return '_' + '_'.join(str(p).replace(' ', '_') for p in parts)


# ================================================================ dialects
class Papyrus(object):
    """Eclipse Papyrus / Eclipse UML2 dialect (XMI 2.5)."""

    extension = '.uml'
    library = 'pathmap://UML_LIBRARIES/UMLPrimitiveTypes.library.uml#'

    def __init__(self, model):
        self.model = model
        self.enum_names = set(e.name for e in model.enums)
        self.local_types = []
        for element in list(model.classes) + list(model.association_classes):
            for attribute in element.attrs:
                if attribute.type not in UML_TYPES and attribute.type not in self.enum_names \
                        and attribute.type not in self.local_types and not self._is_class(attribute.type):
                    self.local_types.append(attribute.type)
        self.applications = []

    def _is_class(self, name):
        return any(c.name == name for c in self.model.classes)

    def _type(self, type_name, indent):
        if type_name in UML_TYPES:
            return '%s<type xmi:type="uml:PrimitiveType" href="%s%s"/>\n' % (indent, self.library, type_name)
        return ''

    def _type_attribute(self, type_name):
        if type_name in UML_TYPES:
            return ''
        return ' type=%s' % quoteattr(ident(type_name))

    @staticmethod
    def _multiplicity(owner_id, mult, indent):
        lower, upper = bounds(mult)
        text = ''
        if (lower, upper) == (1, 1):
            return text
        value = '' if lower == 0 else ' value="%d"' % lower  # Eclipse UML2 omits value="0"
        text += '%s<lowerValue xmi:type="uml:LiteralInteger" xmi:id="%s_lower"%s/>\n' % (indent, owner_id, value)
        if upper != 1:
            text += '%s<upperValue xmi:type="uml:LiteralUnlimitedNatural" xmi:id="%s_upper" value="%s"/>\n' % (
                indent, owner_id, '*' if upper is None else upper)
        return text

    def _default(self, owner_id, attribute, indent):
        if attribute.default is None:
            return ''
        value = attribute.default
        if attribute.type in self.enum_names:
            return ('%s<defaultValue xmi:type="uml:InstanceValue" xmi:id="%s_default" type="%s" instance="%s"/>\n'
                    % (indent, owner_id, ident(attribute.type), ident(attribute.type, value)))
        kind = {'Boolean': 'LiteralBoolean', 'Integer': 'LiteralInteger', 'Real': 'LiteralReal',
                'UnlimitedNatural': 'LiteralUnlimitedNatural'}.get(attribute.type, 'LiteralString')
        if isinstance(value, bool):
            value = 'true' if value else 'false'
        return '%s<defaultValue xmi:type="uml:%s" xmi:id="%s_default" value=%s/>\n' % (
            indent, kind, owner_id, quoteattr(str(value)))

    @staticmethod
    def _comment(owner_id, text, indent):
        if not text:
            return ''
        return ('%s<ownedComment xmi:type="uml:Comment" xmi:id="%s_doc">\n%s  <body>%s</body>\n%s</ownedComment>\n'
                % (indent, owner_id, indent, escape(text), indent))

    def _apply(self, stereotype, base, element_id, tags):
        attributes = ''.join(' %s=%s' % (k, quoteattr(str(v).lower() if isinstance(v, bool) else str(v)))
                             for k, v in tags.items())
        self.applications.append('  <Django:%s xmi:id="%s_%s" base_%s="%s"%s/>\n' % (
            stereotype, element_id, stereotype, base, element_id, attributes))

    def _attribute(self, owner, attribute, indent):
        attribute_id = ident(owner, attribute.name)
        is_id = ' isID="true"' if attribute.is_id else ''
        text = '%s<ownedAttribute xmi:type="uml:Property" xmi:id="%s" name="%s"%s%s>\n' % (
            indent, attribute_id, attribute.name, self._type_attribute(attribute.type), is_id)
        inner = indent + '  '
        text += self._comment(attribute_id, attribute.doc, inner)
        text += self._type(attribute.type, inner)
        text += self._multiplicity(attribute_id, attribute.mult, inner)
        text += self._default(attribute_id, attribute, inner)
        text += '%s</ownedAttribute>\n' % indent
        if attribute.tags:
            self._apply('Field', 'Property', attribute_id, attribute.tags)
        for stereotype in attribute.stereotypes:
            self._apply(stereotype, 'Property', attribute_id, {})
        return text

    def _end(self, relation, which):
        """(id, xml) of the end typed by the ``which`` ('source'/'target') class."""
        cls, role, mult = getattr(relation, which)
        end_id = ident(relation.source[0], relation.target[0], relation.target[1] or '', which)
        return end_id, cls, role, mult

    def _end_xml(self, tag, end_id, cls, role, mult, association_id, composite, indent):
        aggregation = ' aggregation="composite"' if composite else ''
        text = '%s<%s xmi:type="uml:Property" xmi:id="%s" name="%s" type="%s"%s association="%s">\n' % (
            indent, tag, end_id, role, ident(cls), aggregation, association_id)
        text += self._multiplicity(end_id, mult, indent + '  ')
        return text + '%s</%s>\n' % (indent, tag)

    def write(self):
        model = self.model
        owned = dict((c.name, []) for c in model.classes)  # association ends owned by classes
        associations = []
        for number, relation in enumerate(model.relations, 1):
            association_id = ident('assoc', number, relation.source[0], relation.target[0])
            source_id, source_cls, source_role, source_mult = self._end(relation, 'source')
            target_id, target_cls, target_role, target_mult = self._end(relation, 'target')
            owned[source_cls].append(self._end_xml('ownedAttribute', target_id, target_cls, target_role,
                                                   target_mult, association_id, relation.composite, '      '))
            if relation.tags:
                self._apply('Field', 'Property', target_id, relation.tags)
            name = ' name=%s' % quoteattr(relation.name) if relation.name else ''
            text = '    <packagedElement xmi:type="uml:Association" xmi:id="%s"%s memberEnd="%s %s">\n' % (
                association_id, name, source_id, target_id)
            if relation.both:
                owned[target_cls].append(self._end_xml('ownedAttribute', source_id, source_cls, source_role,
                                                       source_mult, association_id, False, '      '))
            else:
                text += self._end_xml('ownedEnd', source_id, source_cls, source_role, source_mult, association_id,
                                      False, '      ')
            associations.append(text + '    </packagedElement>\n')

        out = ['<?xml version="1.0" encoding="UTF-8"?>\n',
               '<!-- %s: %s\n     Eclipse Papyrus dialect (XMI 2.5). Generated by tools/build_examples.py. -->\n'
               % (escape(model.name), escape(model.doc)),
               '<xmi:XMI xmi:version="20131001" xmlns:xmi="http://www.omg.org/spec/XMI/20131001" '
               'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" xmlns:Django="http:///schemas/Django/_dj0/1" '
               'xmlns:uml="http://www.eclipse.org/uml2/5.0.0/UML" '
               'xsi:schemaLocation="http:///schemas/Django/_dj0/1 Django.profile.uml#_dj1">\n',
               '  <uml:Model xmi:id="_model" name=%s>\n' % quoteattr(model.name),
               self._comment('_model', model.doc, '    ').replace(
                   '<ownedComment', '<ownedComment annotatedElement="_model"', 1),
               '    <packageImport xmi:type="uml:PackageImport" xmi:id="_import_types">\n'
               '      <importedPackage xmi:type="uml:Model" href="pathmap://UML_LIBRARIES/'
               'UMLPrimitiveTypes.library.uml#_0"/>\n    </packageImport>\n']
        for type_name in self.local_types:
            out.append('    <packagedElement xmi:type="uml:PrimitiveType" xmi:id="%s" name="%s"/>\n'
                       % (ident(type_name), type_name))
        for enum in model.enums:
            out.append('    <packagedElement xmi:type="uml:Enumeration" xmi:id="%s" name="%s">\n'
                       % (ident(enum.name), enum.name))
            out.append(self._comment(ident(enum.name), enum.doc, '      '))
            for literal in enum.literals:
                out.append('      <ownedLiteral xmi:type="uml:EnumerationLiteral" xmi:id="%s" name=%s/>\n'
                           % (ident(enum.name, literal), quoteattr(literal)))
            out.append('    </packagedElement>\n')
        for cls in model.classes:
            abstract = ' isAbstract="true"' if cls.abstract else ''
            out.append('    <packagedElement xmi:type="uml:Class" xmi:id="%s" name="%s"%s>\n'
                       % (ident(cls.name), cls.name, abstract))
            out.append(self._comment(ident(cls.name), cls.doc, '      '))
            if cls.parent:
                out.append('      <generalization xmi:type="uml:Generalization" xmi:id="%s" general="%s"/>\n'
                           % (ident(cls.name, 'generalization'), ident(cls.parent)))
            for attribute in cls.attrs:
                out.append(self._attribute(cls.name, attribute, '      '))
            out.extend(owned[cls.name])
            out.append('    </packagedElement>\n')
            if cls.tags:
                self._apply('Model', 'Class', ident(cls.name), cls.tags)
            for stereotype in cls.stereotypes:
                self._apply(stereotype, 'Class', ident(cls.name), {})
        out.extend(associations)
        for ac in model.association_classes:
            ends = [(ident(ac.name, end[1]), end) for end in (ac.end1, ac.end2)]
            out.append('    <packagedElement xmi:type="uml:AssociationClass" xmi:id="%s" name="%s" memberEnd="%s">\n'
                       % (ident(ac.name), ac.name, ' '.join(e[0] for e in ends)))
            out.append(self._comment(ident(ac.name), ac.doc, '      '))
            for attribute in ac.attrs:
                out.append(self._attribute(ac.name, attribute, '      '))
            for end_id, (cls, role, mult) in ends:
                out.append(self._end_xml('ownedEnd', end_id, cls, role, mult, ident(ac.name), False, '      '))
            out.append('    </packagedElement>\n')
        if model.tags:
            self._apply('Application', 'Package', '_model', model.tags)
        out.append('    <profileApplication xmi:type="uml:ProfileApplication" xmi:id="_profile_application">\n'
                   '      <appliedProfile xmi:type="uml:Profile" href="Django.profile.uml#_dj_profile"/>\n'
                   '    </profileApplication>\n  </uml:Model>\n')
        out.extend(self.applications)
        out.append('</xmi:XMI>\n')
        return ''.join(out)


class EnterpriseArchitect(object):
    """Enterprise Architect dialect (XMI 2.1, tags and notes in xmi:Extension)."""

    extension = '.xmi'
    type_ids = {'String': 'EAJava_String', 'Integer': 'EAJava_int', 'Boolean': 'EAJava_boolean',
                'Real': 'EAJava_double'}

    def __init__(self, model):
        self.model = model
        self.enum_names = set(e.name for e in model.enums)
        self.extension_elements = []

    def _id(self, *parts):
        return 'EAID_' + '_'.join(str(p).replace(' ', '_') for p in parts)

    def _type(self, type_name):
        if type_name in self.enum_names or any(c.name == type_name for c in self.model.classes):
            return self._id(type_name)
        return self.type_ids.get(type_name, 'EAnone_' + type_name)

    def _bounds(self, owner_id, mult, indent):
        lower, upper = bounds(mult)
        return ('%s<lowerValue xmi:type="uml:LiteralInteger" xmi:id="%s_L" value="%d"/>\n'
                '%s<upperValue xmi:type="uml:LiteralUnlimitedNatural" xmi:id="%s_U" value="%s"/>\n'
                % (indent, owner_id, lower, indent, owner_id, -1 if upper is None else upper))

    def _attribute(self, owner, attribute):
        attribute_id = self._id(owner, attribute.name)
        text = ('        <ownedAttribute xmi:type="uml:Property" xmi:id="%s" name="%s" visibility="private" '
                'isStatic="false" isReadOnly="false" isDerived="false"%s>\n'
                % (attribute_id, attribute.name, ' isID="true"' if attribute.is_id else ''))
        text += self._bounds(attribute_id, attribute.mult, '          ')
        if attribute.default is not None:
            value = attribute.default
            if isinstance(value, bool):
                value = 'true' if value else 'false'
            text += ('          <defaultValue xmi:type="uml:LiteralString" xmi:id="%s_D" value=%s/>\n'
                     % (attribute_id, quoteattr(str(value))))
        text += '          <type xmi:idref="%s"/>\n        </ownedAttribute>\n' % self._type(attribute.type)
        return attribute_id, text

    def _tags(self, owner_id, tags, indent):
        if not tags:
            return ''
        lines = ''.join('%s  <tag xmi:id="%s_T%d" name="%s" value=%s modelElement="%s"/>\n' % (
            indent, owner_id, number, name, quoteattr(str(value).lower() if isinstance(value, bool) else str(value)),
            owner_id) for number, (name, value) in enumerate(tags.items(), 1))
        return '%s<tags>\n%s%s</tags>\n' % (indent, lines, indent)

    def write(self):
        model = self.model
        owned = dict((c.name, []) for c in model.classes)
        associations = []
        for number, relation in enumerate(model.relations, 1):
            association_id = self._id('A%d' % number)
            source_cls, source_role, source_mult = relation.source
            target_cls, target_role, target_mult = relation.target
            target_id = self._id('dst%d' % number)
            source_id = self._id('src%d' % number)
            aggregation = 'composite' if relation.composite else 'none'
            owned[source_cls].append(
                '        <ownedAttribute xmi:type="uml:Property" xmi:id="%s" name="%s" visibility="private" '
                'association="%s" aggregation="%s">\n          <type xmi:idref="%s"/>\n%s        </ownedAttribute>\n'
                % (target_id, target_role, association_id, aggregation, self._id(target_cls),
                   self._bounds(target_id, target_mult, '          ')))
            text = '      <packagedElement xmi:type="uml:Association" xmi:id="%s" visibility="public"%s>\n' % (
                association_id, ' name=%s' % quoteattr(relation.name) if relation.name else '')
            text += ('        <memberEnd xmi:idref="%s"/>\n        <memberEnd xmi:idref="%s"/>\n'
                     % (target_id, source_id))
            role = ' name="%s"' % source_role if source_role else ''
            text += ('        <ownedEnd xmi:type="uml:Property" xmi:id="%s"%s visibility="public" association="%s" '
                     'aggregation="none">\n          <type xmi:idref="%s"/>\n%s        </ownedEnd>\n'
                     % (source_id, role, association_id, self._id(source_cls),
                        self._bounds(source_id, source_mult, '          ')))
            associations.append(text + '      </packagedElement>\n')

        out = ['<?xml version="1.0" encoding="UTF-8"?>\n',
               '<!-- %s: %s\n     Enterprise Architect dialect (XMI 2.1). Generated by tools/build_examples.py. -->\n'
               % (escape(model.name), escape(model.doc)),
               '<xmi:XMI xmi:version="2.1" xmlns:uml="http://schema.omg.org/spec/UML/2.1" '
               'xmlns:xmi="http://schema.omg.org/spec/XMI/2.1">\n',
               '  <xmi:Documentation exporter="Enterprise Architect" exporterVersion="6.5"/>\n',
               '  <uml:Model xmi:type="uml:Model" name=%s visibility="public">\n' % quoteattr(model.name),
               '    <packagedElement xmi:type="uml:Package" xmi:id="%s" name=%s visibility="public">\n'
               % (self._id('package'), quoteattr(model.name))]
        for enum in model.enums:
            out.append('      <packagedElement xmi:type="uml:Enumeration" xmi:id="%s" name="%s" visibility="public">\n'
                       % (self._id(enum.name), enum.name))
            for literal in enum.literals:
                out.append('        <ownedLiteral xmi:type="uml:EnumerationLiteral" xmi:id="%s" name=%s/>\n'
                           % (self._id(enum.name, literal), quoteattr(literal)))
            out.append('      </packagedElement>\n')
        for cls in model.classes:
            class_id = self._id(cls.name)
            out.append('      <packagedElement xmi:type="uml:Class" xmi:id="%s" name="%s" visibility="public"%s>\n'
                       % (class_id, cls.name, ' isAbstract="true"' if cls.abstract else ''))
            if cls.parent:
                out.append('        <generalization xmi:type="uml:Generalization" xmi:id="%s_G" general="%s"/>\n'
                           % (class_id, self._id(cls.parent)))
            attribute_extensions = []
            for attribute in cls.attrs:
                attribute_id, text = self._attribute(cls.name, attribute)
                out.append(text)
                if attribute.tags or attribute.doc or attribute.stereotypes:
                    extra = ''
                    if attribute.doc:
                        extra += '            <documentation value=%s/>\n' % quoteattr(attribute.doc)
                    if attribute.stereotypes:
                        extra += '            <properties stereotype=%s/>\n' % quoteattr(
                            ','.join(attribute.stereotypes))
                    extra += self._tags(attribute_id, attribute.tags, '            ')
                    attribute_extensions.append(
                        '          <attribute xmi:idref="%s" name="%s">\n%s          </attribute>\n'
                        % (attribute_id, attribute.name, extra))
            out.extend(owned[cls.name])
            out.append('      </packagedElement>\n')
            properties = ' documentation=%s' % quoteattr(cls.doc) if cls.doc else ''
            if cls.stereotypes:
                properties += ' stereotype=%s' % quoteattr(','.join(cls.stereotypes))
            element = '        <element xmi:idref="%s" xmi:type="uml:Class" name="%s" scope="public">\n' % (
                class_id, cls.name)
            element += '          <properties isSpecification="false" sType="Class" nType="0" scope="public"%s/>\n' % (
                properties)
            element += self._tags(class_id, cls.tags, '          ')
            if attribute_extensions:
                element += '          <attributes>\n%s          </attributes>\n' % ''.join(attribute_extensions)
            self.extension_elements.append(element + '        </element>\n')
        out.extend(associations)
        out.append('    </packagedElement>\n  </uml:Model>\n')
        if model.tags:  # tagged values of the package holding the model
            self.extension_elements.insert(0, '        <element xmi:idref="%s" xmi:type="uml:Package" name=%s>\n%s'
                                           '        </element>\n' % (self._id('package'), quoteattr(model.name),
                                                                     self._tags(self._id('package'), model.tags,
                                                                                '          ')))
        out.append('  <xmi:Extension extender="Enterprise Architect" extenderID="6.5">\n    <elements>\n')
        out.extend(self.extension_elements)
        out.append('    </elements>\n  </xmi:Extension>\n</xmi:XMI>\n')
        return ''.join(out)


class VisualParadigm(object):
    """Visual Paradigm XML export, with SQLAlchemy-style types and tags (as found in SQLAlchemy/colander models)."""

    extension = '.xml'

    def __init__(self, model):
        self.model = model

    @staticmethod
    def _tagged_values(owner_id, tags, indent):
        if not tags:
            return ''
        values = ''.join('%s      <TaggedValue Id="%s_tv%d" Name="%s" Type="%s" Value=%s/>\n' % (
            indent, owner_id, number, name, 'Boolean' if isinstance(value, bool) else 'Text',
            quoteattr(str(value))) for number, (name, value) in enumerate(tags.items(), 1))
        return ('%s<TaggedValues>\n%s  <TaggedValueContainer Id="%s_tvc">\n%s    <ModelChildren>\n%s%s    '
                '</ModelChildren>\n%s  </TaggedValueContainer>\n%s</TaggedValues>\n'
                % (indent, indent, owner_id, indent, values, indent, indent, indent))

    def write(self):
        model = self.model
        out = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n',
               '<!-- %s: %s\n     Visual Paradigm XML export (types and tags in the SQLAlchemy/colander style).\n'
               '     Generated by tools/build_examples.py. -->\n' % (escape(model.name), escape(model.doc)),
               '<Project Author="uml2fmw examples" Name=%s UmlVersion="2.x" Xml_structure="simple">\n'
               % quoteattr(model.name),
               '  <Models>\n']
        for cls in model.classes:
            class_id = 'c_' + cls.name
            out.append('    <Class Abstract="%s" Id="%s" Name="%s" Visibility="public">\n'
                       % ('true' if cls.abstract else 'false', class_id, cls.name))
            if cls.stereotypes:
                out.append('      <Stereotypes>\n%s      </Stereotypes>\n' % ''.join(
                    '        <Stereotype Idref="st_%s" Name="%s"/>\n' % (s, s) for s in cls.stereotypes))
            out.append(self._tagged_values(class_id, cls.tags, '      '))
            out.append('      <ModelChildren>\n')
            for attribute in cls.attrs:
                attribute_id = 'a_%s_%s' % (cls.name, attribute.name)
                tags = dict(attribute.tags)
                if attribute.doc:
                    tags.setdefault('description', attribute.doc)
                body = self._tagged_values(attribute_id, tags, '          ')
                out.append('        <Attribute Id="%s" Name="%s" Type=%s Visibility="private"%s>\n%s        '
                           '</Attribute>\n' % (attribute_id, attribute.name, quoteattr(attribute.type),
                                               '' if attribute.default is None
                                               else ' InitialValue=%s' % quoteattr(str(attribute.default)), body))
            for name, parameters, returns in cls.ops:
                operation_id = 'o_%s_%s' % (cls.name, name)
                out.append('        <Operation Id="%s" Name="%s" ReturnType=%s Visibility="public">\n'
                           '          <ModelChildren>\n' % (operation_id, name, quoteattr(returns or 'void')))
                for parameter, type_name in parameters:
                    out.append('            <Parameter Id="%s_%s" Name="%s" Type=%s/>\n'
                               % (operation_id, parameter, parameter, quoteattr(type_name)))
                out.append('          </ModelChildren>\n        </Operation>\n')
            out.append('      </ModelChildren>\n    </Class>\n')
        out.append('    <ModelRelationshipContainer Id="mrc_root" Name="relationships">\n      <ModelChildren>\n')
        generalizations = [c for c in model.classes if c.parent]
        if generalizations:
            out.append('        <ModelRelationshipContainer Id="mrc_gen" Name="Generalization">\n'
                       '          <ModelChildren>\n')
            for cls in generalizations:
                out.append('            <Generalization From="c_%s" Id="g_%s" To="c_%s"/>\n'
                           % (cls.parent, cls.name, cls.name))
            out.append('          </ModelChildren>\n        </ModelRelationshipContainer>\n')
        out.append('        <ModelRelationshipContainer Id="mrc_assoc" Name="Association">\n'
                   '          <ModelChildren>\n')
        for number, relation in enumerate(model.relations, 1):
            source_cls, _, source_mult = relation.source
            target_cls, target_role, target_mult = relation.target
            association_id = 'as%d_%s_%s' % (number, source_cls, target_role)
            out.append('            <Association EndRelationshipFromMetaModelElement="c_%s" '
                       'EndRelationshipToMetaModelElement="c_%s" Id="%s" Name="%s">\n'
                       % (source_cls, target_cls, association_id, target_role))
            out.append('              <FromEnd><AssociationEnd Id="%s_from" Multiplicity="%s"/></FromEnd>\n'
                       % (association_id, source_mult))
            out.append('              <ToEnd><AssociationEnd Id="%s_to" Multiplicity="%s"/></ToEnd>\n'
                       % (association_id, target_mult))
            out.append(self._tagged_values(association_id, relation.tags, '              '))
            out.append('            </Association>\n')
        out.append('          </ModelChildren>\n        </ModelRelationshipContainer>\n'
                   '      </ModelChildren>\n    </ModelRelationshipContainer>\n  </Models>\n</Project>\n')
        return ''.join(out)


DIALECTS = {'papyrus': Papyrus, 'ea': EnterpriseArchitect, 'vp': VisualParadigm}
DIALECT_NAMES = {'papyrus': 'Eclipse Papyrus XMI', 'ea': 'Enterprise Architect XMI', 'vp': 'Visual Paradigm XML'}


# ================================================================ examples
def auto_now_add(name='createdAt'):
    return A(name, 'DateTime', tags={'auto_now_add': True})


EXAMPLES = [
    M('ecommerce_store', 'Online Store', 'ea',
      'Online store: catalogue, customers, orders and payments.',
      enums=[E('OrderStatus', ['pending', 'paid', 'shipped', 'delivered', 'cancelled']),
             E('PaymentMethod', ['credit card', 'bank transfer', 'paypal'])],
      classes=[
          C('Category', [A('name', 'String', tags={'max_length': 100, 'unique': True}),
                         A('slug', 'String', tags={'field_type': 'SlugField', 'unique': True}),
                         A('description', 'Text', '0..1')],
            doc='Group of products; categories can be nested.', tags={'verbose_name_plural': 'categories'}),
          C('Product', [A('name', 'String', tags={'max_length': 200}),
                        A('sku', 'String', tags={'max_length': 32, 'unique': True}, doc='Stock keeping unit.'),
                        A('description', 'Text', '0..1'),
                        A('price', 'Decimal', tags={'max_digits': 10, 'decimal_places': 2}),
                        A('stock', 'Integer', default=0),
                        A('active', 'Boolean', default=True),
                        auto_now_add()],
            doc='An item for sale.', tags={'ordering': 'name'}),
          C('Customer', [A('fullName', 'String'), A('email', 'Email', tags={'unique': True}),
                         A('phone', 'String', '0..1', tags={'max_length': 30}), auto_now_add()]),
          C('Address', [A('street', 'String'), A('city', 'String', tags={'max_length': 100}),
                        A('postalCode', 'String', tags={'max_length': 20}),
                        A('country', 'String', tags={'max_length': 60})],
            tags={'verbose_name_plural': 'addresses'}),
          C('Order', [A('number', 'String', tags={'max_length': 20, 'unique': True}),
                      A('placedAt', 'DateTime'),
                      A('status', 'OrderStatus', default='pending'),
                      A('notes', 'Text', '0..1')],
            doc='A purchase made by a customer.', tags={'ordering': '-placedAt'}),
          C('OrderItem', [A('quantity', 'Integer', default=1),
                          A('unitPrice', 'Decimal', tags={'max_digits': 10, 'decimal_places': 2})]),
          C('Payment', [A('amount', 'Decimal', tags={'max_digits': 10, 'decimal_places': 2}),
                        A('method', 'PaymentMethod'), A('paidAt', 'DateTime')]),
      ],
      relations=[
          R(('Category', 'children', '*'), ('Category', 'parent', '0..1')),
          R(('Product', 'products', '*'), ('Category', 'categories', '*')),
          R(('Customer', 'customer', '1'), ('Address', 'addresses', '*'), composite=True),
          R(('Order', 'orders', '*'), ('Customer', 'customer', '1')),
          R(('Order', 'shippedOrders', '*'), ('Address', 'shippingAddress', '0..1')),
          R(('Order', 'order', '1'), ('OrderItem', 'items', '1..*'), composite=True),
          R(('OrderItem', 'orderItems', '*'), ('Product', 'product', '1')),
          R(('Order', 'order', '1'), ('Payment', 'payment', '0..1'), composite=True),
      ],
      summary='Nested categories, many-to-many, compositions, a one-to-one payment, two enumerations'),

    M('clinic_appointments', 'Clinic Appointments', 'papyrus',
      'Medical clinic: patients, doctors, rooms, appointments and prescriptions.',
      enums=[E('AppointmentStatus', ['scheduled', 'confirmed', 'completed', 'cancelled', 'no show'])],
      classes=[
          C('Person', [A('fullName', 'String'), A('birthDate', 'Date', '0..1'),
                       A('phone', 'String', '0..1', tags={'max_length': 30}), A('email', 'Email', '0..1')],
            abstract=True, doc='Common data of patients and doctors.'),
          C('Patient', [A('medicalRecordNumber', 'String', tags={'max_length': 20, 'unique': True}),
                        A('allergies', 'Text', '0..1'), A('insuranceNumber', 'String', '0..1')],
            parent='Person'),
          C('Doctor', [A('licenseNumber', 'String', tags={'max_length': 30, 'unique': True})], parent='Person',
            tags={'create_roles': '', 'update_roles': ''}),
          C('Specialty', [A('name', 'String', tags={'max_length': 100, 'unique': True})],
            tags={'verbose_name_plural': 'specialties', 'create_roles': '', 'update_roles': ''}),
          C('Room', [A('number', 'String', tags={'max_length': 10, 'unique': True}), A('floor', 'Integer')]),
          C('Appointment', [A('scheduledAt', 'DateTime'), A('durationMinutes', 'Integer', default=30),
                            A('status', 'AppointmentStatus', default='scheduled'), A('reason', 'Text', '0..1')],
            tags={'ordering': '-scheduledAt'}),
          C('Prescription', [A('issuedOn', 'Date', default='today'), A('instructions', 'Text')],
            tags={'view_roles': 'doctor', 'create_roles': 'doctor', 'update_roles': 'doctor'}),
          C('Medication', [A('name', 'String'), A('dosage', 'String', tags={'max_length': 50})]),
      ],
      relations=[
          R(('Doctor', 'doctors', '*'), ('Specialty', 'specialties', '1..*')),
          R(('Appointment', 'appointments', '*'), ('Patient', 'patient', '1')),
          R(('Appointment', 'appointments', '*'), ('Doctor', 'doctor', '1')),
          R(('Appointment', 'appointments', '*'), ('Room', 'room', '0..1')),
          R(('Appointment', 'appointment', '1'), ('Prescription', 'prescriptions', '*'), composite=True),
          R(('Prescription', 'prescriptions', '*'), ('Medication', 'medications', '1..*')),
      ],
      summary='Abstract base class, required many-to-many, date defaults, custom roles',
      tags={'roles': 'receptionist, doctor', 'create_roles': 'receptionist', 'update_roles': 'receptionist'}),

    M('school_courses', 'School Courses', 'papyrus',
      'Learning platform: instructors, courses, modules, lessons and enrollments.',
      enums=[E('Level', ['beginner', 'intermediate', 'advanced'])],
      classes=[
          C('Instructor', [A('fullName', 'String'), A('email', 'Email', tags={'unique': True}),
                           A('bio', 'Text', '0..1')]),
          C('Course', [A('title', 'String'), A('code', 'String', tags={'max_length': 12, 'unique': True}),
                       A('description', 'Text'), A('level', 'Level', default='beginner'),
                       A('startsOn', 'Date', '0..1'),
                       A('price', 'Decimal', default='0.00', tags={'max_digits': 8, 'decimal_places': 2}),
                       A('published', 'Boolean', default=False)],
            stereotypes=['view_class']),
          C('Module', [A('title', 'String'), A('position', 'Integer')], tags={'ordering': 'position'}),
          C('Lesson', [A('title', 'String'), A('content', 'Text'), A('videoUrl', 'URL', '0..1'),
                       A('durationMinutes', 'UnlimitedNatural')]),
          C('Student', [A('fullName', 'String'), A('email', 'Email', tags={'unique': True})],
            stereotypes=['view_class']),
          C('Tag', [A('name', 'String', tags={'max_length': 50, 'unique': True})]),
      ],
      relations=[
          R(('Course', 'courses', '*'), ('Instructor', 'instructor', '1')),
          R(('Course', 'course', '1'), ('Module', 'modules', '*'), composite=True),
          R(('Module', 'module', '1'), ('Lesson', 'lessons', '*'), composite=True),
          R(('Course', 'courses', '*'), ('Tag', 'tags', '*')),
      ],
      association_classes=[AC('Enrollment', [auto_now_add('enrolledAt'),
                                             A('grade', 'Decimal', '0..1', tags={'max_digits': 4,
                                                                                 'decimal_places': 1}),
                                             A('completed', 'Boolean', default=False)],
                              ('Student', 'student', '*'), ('Course', 'course', '*'),
                              doc='A student taking a course.')],
      summary='Association class, "view_class" stereotype, ordering, positive integers'),

    M('hr_payroll', 'HR Payroll', 'papyrus',
      'Human resources: departments, positions, employees, contracts, payslips and leave requests.',
      enums=[E('ContractType', ['permanent', 'fixed term', 'internship', 'contractor']),
             E('LeaveType', ['vacation', 'sick', 'parental', 'unpaid']),
             E('LeaveStatus', ['requested', 'approved', 'rejected'])],
      classes=[
          C('Department', [A('name', 'String', tags={'max_length': 100, 'unique': True}),
                           A('costCenter', 'String', '0..1', tags={'max_length': 20})]),
          C('Position', [A('title', 'String'),
                         A('minSalary', 'Decimal', tags={'max_digits': 10, 'decimal_places': 2}),
                         A('maxSalary', 'Decimal', tags={'max_digits': 10, 'decimal_places': 2})]),
          C('Employee', [A('employeeNumber', 'String', is_id=True, tags={'max_length': 10},
                           doc='Identifier used by payroll, e.g. E0042.'),
                         A('fullName', 'String'), A('email', 'Email', tags={'unique': True}),
                         A('hireDate', 'Date'), A('active', 'Boolean', default=True)]),
          C('Contract', [A('type', 'ContractType'), A('startDate', 'Date'), A('endDate', 'Date', '0..1'),
                         A('salary', 'Decimal', tags={'max_digits': 10, 'decimal_places': 2}),
                         A('weeklyHours', 'Integer', default=40)],
            tags={'view_roles': 'hr_officer, payroll_clerk'}),
          C('Payslip', [A('periodStart', 'Date'), A('periodEnd', 'Date'),
                        A('grossPay', 'Decimal', tags={'max_digits': 10, 'decimal_places': 2}),
                        A('netPay', 'Decimal', tags={'max_digits': 10, 'decimal_places': 2}),
                        A('paidOn', 'Date', '0..1')],
            tags={'ordering': '-periodStart', 'view_roles': 'hr_officer, payroll_clerk',
                  'create_roles': 'payroll_clerk', 'update_roles': 'payroll_clerk'}),
          C('LeaveRequest', [A('type', 'LeaveType'), A('status', 'LeaveStatus', default='requested'),
                             A('startDate', 'Date'), A('endDate', 'Date'), A('reason', 'Text', '0..1')],
            tags={'create_roles': '*'}),
      ],
      relations=[
          R(('Department', 'subdepartments', '*'), ('Department', 'parent', '0..1')),
          R(('Employee', 'employees', '*'), ('Department', 'department', '1')),
          R(('Employee', 'employees', '*'), ('Position', 'position', '0..1')),
          R(('Employee', 'reports', '*'), ('Employee', 'manager', '0..1')),
          R(('Department', 'headedDepartment', '0..1'), ('Employee', 'head', '0..1')),
          R(('Employee', 'employee', '1'), ('Contract', 'contracts', '*'), composite=True),
          R(('Employee', 'employee', '1'), ('Payslip', 'payslips', '*'), composite=True),
          R(('Employee', 'employee', '1'), ('LeaveRequest', 'leaveRequests', '*'), composite=True),
          R(('LeaveRequest', 'approvedRequests', '*'), ('Employee', 'approvedBy', '0..1')),
      ],
      summary='Text primary key (isID), self-associations, optional one-to-one, several references to one class, '
              'custom roles',
      tags={'roles': 'hr_officer, payroll_clerk, staff', 'create_roles': 'hr_officer',
            'update_roles': 'hr_officer'}),

    M('hotel_reservations', 'Hotel Reservations', 'papyrus',
      'Hotel: rooms, amenities, guests, reservations and invoices.',
      enums=[E('RoomType', ['single', 'double', 'twin', 'suite']),
             E('ReservationStatus', ['pending', 'confirmed', 'checked in', 'checked out', 'cancelled'])],
      classes=[
          C('Hotel', [A('name', 'String'), A('address', 'String'), A('city', 'String', tags={'max_length': 100}),
                      A('stars', 'Integer', '0..1')]),
          C('Room', [A('number', 'String', tags={'max_length': 10}), A('type', 'RoomType'), A('floor', 'Integer'),
                     A('pricePerNight', 'Decimal', tags={'max_digits': 8, 'decimal_places': 2}),
                     A('capacity', 'Integer', default=2)]),
          C('Amenity', [A('name', 'String', tags={'max_length': 60, 'unique': True})],
            tags={'verbose_name_plural': 'amenities'}),
          C('Guest', [A('fullName', 'String'), A('email', 'Email'), A('phone', 'String', '0..1'),
                      A('documentNumber', 'String', '0..1', tags={'max_length': 30}),
                      A('nationality', 'String', '0..1', tags={'max_length': 60})]),
          C('Reservation', [A('code', 'String', tags={'max_length': 12, 'unique': True}),
                            A('checkIn', 'Date'), A('checkOut', 'Date'), A('adults', 'Integer', default=1),
                            A('children', 'Integer', default=0),
                            A('status', 'ReservationStatus', default='pending'), auto_now_add()],
            tags={'ordering': '-checkIn'}),
          C('Invoice', [A('number', 'String', tags={'max_length': 20, 'unique': True}), A('issuedAt', 'DateTime'),
                        A('total', 'Decimal', tags={'max_digits': 10, 'decimal_places': 2}),
                        A('paid', 'Boolean', default=False)]),
      ],
      relations=[
          R(('Hotel', 'hotel', '1'), ('Room', 'rooms', '*'), composite=True),
          R(('Room', 'rooms', '*'), ('Amenity', 'amenities', '*')),
          R(('Reservation', 'reservations', '*'), ('Guest', 'guest', '1')),
          R(('Reservation', 'reservations', '*'), ('Room', 'rooms', '1..*')),
          R(('Reservation', 'reservation', '1'), ('Invoice', 'invoice', '0..1'), composite=True),
      ],
      summary='Required many-to-many, one-to-one composition, enumeration defaults'),

    M('event_ticketing', 'Event Ticketing', 'papyrus',
      'Event ticketing: venues, organizers, events, performers, ticket types and tickets.',
      enums=[E('TicketStatus', ['reserved', 'paid', 'used', 'refunded'])],
      classes=[
          C('Venue', [A('name', 'String'), A('address', 'String'), A('city', 'String', tags={'max_length': 100}),
                      A('capacity', 'UnlimitedNatural')]),
          C('Organizer', [A('name', 'String'), A('email', 'Email'), A('website', 'URL', '0..1')]),
          C('Event', [A('title', 'String'), A('description', 'Text'), A('startsAt', 'DateTime'),
                      A('endsAt', 'DateTime', '0..1'), A('published', 'Boolean', default=False)],
            tags={'ordering': 'startsAt'}),
          C('Performer', [A('name', 'String'), A('bio', 'Text', '0..1')]),
          C('TicketType', [A('name', 'String', tags={'max_length': 60}),
                           A('price', 'Decimal', tags={'max_digits': 8, 'decimal_places': 2}),
                           A('quantity', 'UnlimitedNatural')]),
          C('Attendee', [A('fullName', 'String'), A('email', 'Email')]),
          C('Ticket', [A('code', 'UUID', is_id=True, doc='Printed on the ticket as a QR code.'),
                       A('status', 'TicketStatus', default='reserved'), auto_now_add('purchasedAt')]),
      ],
      relations=[
          R(('Event', 'events', '*'), ('Venue', 'venue', '1')),
          R(('Event', 'events', '*'), ('Organizer', 'organizer', '1')),
          R(('Event', 'events', '*'), ('Performer', 'lineup', '*')),
          R(('Event', 'event', '1'), ('TicketType', 'ticketTypes', '*'), composite=True),
          R(('Ticket', 'tickets', '*'), ('TicketType', 'ticketType', '1')),
          R(('Ticket', 'tickets', '*'), ('Attendee', 'attendee', '1')),
      ],
      summary='UUID primary key, role names ("lineup"), compositions'),

    M('blog_cms', 'Blog CMS', 'papyrus',
      'Blog and content management: authors, posts, categories, tags, comments and pages.',
      enums=[E('PostStatus', ['draft', 'review', 'published', 'archived'])],
      classes=[
          C('Author', [A('username', 'String', tags={'max_length': 50, 'unique': True}), A('displayName', 'String'),
                       A('email', 'Email', tags={'unique': True}), A('bio', 'Text', '0..1')]),
          C('Category', [A('name', 'String', tags={'max_length': 100}),
                         A('slug', 'Slug', tags={'unique': True})], tags={'verbose_name_plural': 'categories'}),
          C('Tag', [A('name', 'String', tags={'max_length': 50, 'unique': True}), A('slug', 'Slug')]),
          C('Post', [A('title', 'String'), A('slug', 'Slug', tags={'unique': True}),
                     A('excerpt', 'String', '0..1', tags={'max_length': 300}), A('body', 'Text'),
                     A('status', 'PostStatus', default='draft'), A('publishedAt', 'DateTime', '0..1'),
                     auto_now_add(), A('updatedAt', 'DateTime', tags={'auto_now': True})],
            tags={'ordering': '-createdAt'}),
          C('Comment', [A('authorName', 'String', tags={'max_length': 100}), A('authorEmail', 'Email'),
                        A('body', 'Text'), A('approved', 'Boolean', default=False), auto_now_add()]),
          C('Page', [A('title', 'String'), A('slug', 'Slug', tags={'unique': True}), A('body', 'Text'),
                     A('showInMenu', 'Boolean', default=False), A('position', 'Integer', default=0)],
            doc='Static page of the site (about, contact...).', tags={'ordering': 'position'}),
      ],
      relations=[
          R(('Category', 'children', '*'), ('Category', 'parent', '0..1')),
          R(('Post', 'posts', '*'), ('Author', 'author', '1')),
          R(('Post', 'posts', '*'), ('Category', 'category', '0..1')),
          R(('Post', 'posts', '*'), ('Tag', 'tags', '*')),
          R(('Post', 'post', '1'), ('Comment', 'comments', '*'), composite=True),
          R(('Comment', 'replies', '*'), ('Comment', 'parent', '0..1')),
      ],
      summary='Slugs, auto_now/auto_now_add timestamps, threaded comments (self-association)'),

    M('project_tracker', 'Project Tracker', 'papyrus',
      'Issue tracker: users, projects, milestones, labels, issues and comments.',
      enums=[E('IssueType', ['bug', 'feature', 'task']),
             E('Priority', ['low', 'medium', 'high', 'critical']),
             E('IssueStatus', ['open', 'in progress', 'in review', 'closed'])],
      classes=[
          C('User', [A('username', 'String', tags={'max_length': 50, 'unique': True}), A('fullName', 'String'),
                     A('email', 'Email', tags={'unique': True}), A('active', 'Boolean', default=True)]),
          C('Project', [A('key', 'String', tags={'max_length': 10, 'unique': True},
                          doc='Short code used in issue references, e.g. WEB.'),
                        A('name', 'String'), A('description', 'Text', '0..1'), auto_now_add()],
            stereotypes=['view_class']),
          C('Milestone', [A('title', 'String'), A('dueOn', 'Date', '0..1'), A('closed', 'Boolean', default=False)]),
          C('Label', [A('name', 'String', tags={'max_length': 50}),
                      A('color', 'String', default='#cccccc', tags={'max_length': 7})]),
          C('Issue', [A('number', 'Integer'), A('title', 'String'), A('description', 'Text', '0..1'),
                      A('type', 'IssueType', default='task'), A('priority', 'Priority', default='medium'),
                      A('status', 'IssueStatus', default='open'), A('estimateHours', 'Real', '0..1'),
                      auto_now_add(), A('updatedAt', 'DateTime', tags={'auto_now': True})],
            stereotypes=['view_class'], tags={'ordering': '-createdAt'}),
          C('IssueComment', [A('body', 'Text'), auto_now_add()]),
      ],
      relations=[
          R(('Project', 'ownedProjects', '*'), ('User', 'owner', '1')),
          R(('Project', 'projects', '*'), ('User', 'members', '*')),
          R(('Project', 'project', '1'), ('Milestone', 'milestones', '*'), composite=True),
          R(('Project', 'project', '1'), ('Label', 'labels', '*'), composite=True),
          R(('Project', 'project', '1'), ('Issue', 'issues', '*'), composite=True),
          R(('Issue', 'reportedIssues', '*'), ('User', 'reporter', '1')),
          R(('Issue', 'assignedIssues', '*'), ('User', 'assignee', '0..1')),
          R(('Issue', 'issues', '*'), ('Milestone', 'milestone', '0..1')),
          R(('Issue', 'issues', '*'), ('Label', 'labels', '*')),
          R(('Issue', 'blocks', '*'), ('Issue', 'blockedBy', '*')),
          R(('Issue', 'issue', '1'), ('IssueComment', 'comments', '*'), composite=True),
          R(('IssueComment', 'comments', '*'), ('User', 'author', '1')),
      ],
      summary='Several references to the same class, self many-to-many, "view_class" stereotype'),

    M('restaurant_orders', 'Restaurant Orders', 'vp',
      'Restaurant: menu, dining tables, waiters, orders and reservations.',
      enums=[],
      classes=[
          C('Category', [A('id', 'Integer', tags={'primary_key': True}), A('name', 'String(50)')],
            tags={'tablename': 'category', 'title': 'Menu categories'}),
          C('MenuItem', [A('id', 'Integer', tags={'primary_key': True}),
                         A('name', 'String(100)', tags={'title': 'Dish'}),
                         A('description', 'Text', tags={'nullable': True}),
                         A('price', 'Numeric(8, 2)'), A('available', 'Boolean')],
            stereotypes=['view_class'], tags={'tablename': 'menu_item', 'title': 'Menu'}),
          C('DiningTable', [A('id', 'Integer', tags={'primary_key': True}), A('number', 'Integer'),
                            A('seats', 'Integer')], tags={'tablename': 'dining_table'}),
          C('Waiter', [A('id', 'Integer', tags={'primary_key': True}), A('name', 'String(100)')]),
          C('CustomerOrder', [A('id', 'Integer', tags={'primary_key': True}), A('openedAt', 'DateTime'),
                              A('closedAt', 'DateTime', tags={'nullable': True}),
                              A('notes', 'Text', tags={'nullable': True})],
            stereotypes=['view_class'], tags={'tablename': 'customer_order', 'title': 'Orders'}),
          C('OrderLine', [A('id', 'Integer', tags={'primary_key': True}), A('quantity', 'Integer'),
                          A('notes', 'String(200)', tags={'nullable': True})], tags={'tablename': 'order_line'}),
          C('Reservation', [A('id', 'Integer', tags={'primary_key': True}), A('guestName', 'String(100)'),
                            A('phone', 'String(20)'), A('reservedFor', 'DateTime'), A('people', 'Integer')],
            stereotypes=['view_class'], tags={'title': 'Reservations'},
            ops=[('confirm', [('by', 'String')], 'Boolean')]),
      ],
      relations=[
          R(('MenuItem', '', '0..*'), ('Category', 'category', '1')),
          R(('CustomerOrder', '', '0..*'), ('DiningTable', 'table', '1')),
          R(('CustomerOrder', '', '0..*'), ('Waiter', 'waiter', '1')),
          R(('OrderLine', '', '0..*'), ('CustomerOrder', 'order', '1')),
          R(('OrderLine', '', '0..*'), ('MenuItem', 'item', '1')),
          R(('Reservation', '', '0..*'), ('DiningTable', 'table', '0..1')),
      ],
      summary='Visual Paradigm export in the SQLAlchemy style (SQLAlchemy types, tablename/nullable tags)'),

    M('car_rental', 'Car Rental', 'papyrus',
      'Car rental: branches, vehicle models, cars and vans, customers, rentals and maintenance.',
      enums=[E('FuelType', ['petrol', 'diesel', 'hybrid', 'electric']),
             E('Transmission', ['manual', 'automatic']),
             E('VehicleStatus', ['available', 'rented', 'maintenance', 'retired'])],
      classes=[
          C('Branch', [A('name', 'String'), A('city', 'String', tags={'max_length': 100}), A('address', 'String'),
                       A('phone', 'String', tags={'max_length': 30})], tags={'verbose_name_plural': 'branches'}),
          C('VehicleModel', [A('make', 'String', tags={'max_length': 50}),
                             A('model', 'String', tags={'max_length': 50}),
                             A('seats', 'Integer'), A('fuel', 'FuelType'), A('transmission', 'Transmission'),
                             A('dailyRate', 'Decimal', tags={'max_digits': 8, 'decimal_places': 2})]),
          C('Vehicle', [A('plate', 'String', is_id=True, tags={'max_length': 10}),
                        A('vin', 'String', tags={'max_length': 17, 'unique': True}),
                        A('year', 'Integer'), A('mileage', 'Integer', default=0),
                        A('status', 'VehicleStatus', default='available'), A('color', 'String', '0..1')],
            doc='A vehicle of the fleet, identified by its plate.'),
          C('Car', [A('doors', 'Integer', default=4)], parent='Vehicle'),
          C('Van', [A('cargoVolume', 'Real', doc='Cubic meters.')], parent='Vehicle'),
          C('Customer', [A('fullName', 'String'), A('email', 'Email'), A('phone', 'String', tags={'max_length': 30}),
                         A('driverLicense', 'String', tags={'max_length': 30, 'unique': True}),
                         A('licenseExpires', 'Date')]),
          C('Rental', [A('pickupAt', 'DateTime'), A('dueAt', 'DateTime'), A('returnedAt', 'DateTime', '0..1'),
                       A('startMileage', 'Integer'), A('endMileage', 'Integer', '0..1'),
                       A('totalPrice', 'Decimal', '0..1', tags={'max_digits': 10, 'decimal_places': 2})],
            tags={'ordering': '-pickupAt'}),
          C('MaintenanceRecord', [A('performedOn', 'Date'), A('description', 'Text'),
                                  A('cost', 'Decimal', tags={'max_digits': 10, 'decimal_places': 2}),
                                  A('garage', 'String', '0..1')]),
      ],
      relations=[
          R(('Vehicle', 'vehicles', '*'), ('VehicleModel', 'model', '1'), tags={'verbose_name': 'vehicle model'}),
          R(('Vehicle', 'vehicles', '*'), ('Branch', 'homeBranch', '1')),
          R(('Rental', 'rentals', '*'), ('Customer', 'customer', '1')),
          R(('Rental', 'rentals', '*'), ('Vehicle', 'vehicle', '1')),
          R(('Rental', 'pickups', '*'), ('Branch', 'pickupBranch', '1')),
          R(('Rental', 'returns', '*'), ('Branch', 'returnBranch', '0..1')),
          R(('Vehicle', 'vehicle', '1'), ('MaintenanceRecord', 'maintenance', '*'), composite=True),
      ],
      summary='Inheritance between concrete classes with a text primary key, tagged association'),

    M('warehouse_inventory', 'Warehouse Inventory', 'ea',
      'Warehouse: suppliers, warehouses, locations, items, stock levels, movements and purchase orders.',
      enums=[E('MovementType', ['receipt', 'shipment', 'transfer', 'adjustment']),
             E('PurchaseOrderStatus', ['draft', 'sent', 'received', 'cancelled'])],
      classes=[
          C('Supplier', [A('name', 'String'), A('email', 'Email'),
                         A('phone', 'String', '0..1', tags={'max_length': 30}),
                         A('taxId', 'String', tags={'max_length': 20, 'unique': True})],
            tags={'create_roles': 'purchaser', 'update_roles': 'purchaser'}),
          C('Warehouse', [A('code', 'String', tags={'max_length': 10, 'unique': True}), A('name', 'String'),
                          A('address', 'String')], stereotypes=['view_class']),
          C('Location', [A('code', 'String', tags={'max_length': 20}), A('aisle', 'String', tags={'max_length': 10}),
                         A('shelf', 'String', '0..1', tags={'max_length': 10})]),
          C('Item', [A('sku', 'String', tags={'max_length': 32, 'unique': True}), A('name', 'String'),
                     A('unit', 'String', default='unit', tags={'max_length': 20}),
                     A('reorderLevel', 'Integer', default=0), A('weightKg', 'Real', '0..1')],
            doc='A product kept in stock.', stereotypes=['view_class'], tags={'tablename': 'stock_item'}),
          C('StockLevel', [A('quantity', 'Integer', default=0)]),
          C('StockMovement', [A('type', 'MovementType'), A('quantity', 'Integer'),
                              A('movedAt', 'DateTime', default='now'), A('reference', 'String', '0..1')],
            stereotypes=['view_class'], tags={'ordering': '-movedAt'}),
          C('PurchaseOrder', [A('number', 'String', tags={'max_length': 20, 'unique': True}), A('orderedOn', 'Date'),
                              A('status', 'PurchaseOrderStatus', default='draft'), A('expectedOn', 'Date', '0..1')],
            stereotypes=['view_class'], tags={'create_roles': 'purchaser', 'update_roles': 'purchaser'}),
          C('PurchaseOrderLine', [A('quantity', 'Integer'),
                                  A('unitCost', 'Decimal', tags={'max_digits': 10, 'decimal_places': 2})],
            tags={'create_roles': 'purchaser', 'update_roles': 'purchaser'}),
      ],
      relations=[
          R(('Warehouse', 'warehouse', '1'), ('Location', 'locations', '*'), composite=True),
          R(('Item', 'items', '*'), ('Supplier', 'suppliers', '*')),
          R(('StockLevel', 'stockLevels', '*'), ('Item', 'item', '1')),
          R(('StockLevel', 'stockLevels', '*'), ('Location', 'location', '1')),
          R(('StockMovement', 'movements', '*'), ('Item', 'item', '1')),
          R(('StockMovement', 'departures', '*'), ('Location', 'fromLocation', '0..1')),
          R(('StockMovement', 'arrivals', '*'), ('Location', 'toLocation', '0..1')),
          R(('PurchaseOrder', 'purchaseOrders', '*'), ('Supplier', 'supplier', '1')),
          R(('PurchaseOrder', 'purchaseOrder', '1'), ('PurchaseOrderLine', 'lines', '1..*'), composite=True),
          R(('PurchaseOrderLine', 'orderLines', '*'), ('Item', 'item', '1')),
      ],
      summary='Enterprise Architect tags and stereotypes, "now" default, two references to one class, custom roles',
      tags={'roles': 'purchaser, storekeeper, auditor', 'create_roles': 'storekeeper',
            'update_roles': 'storekeeper'}),

    M('help_desk', 'Help Desk', 'papyrus',
      'Help desk: organizations, customers, agents, teams, SLA policies, tickets and messages.',
      enums=[E('TicketPriority', ['low', 'normal', 'high', 'urgent']),
             E('TicketStatus', ['new', 'open', 'pending', 'resolved', 'closed']),
             E('Channel', ['email', 'phone', 'web', 'chat'])],
      classes=[
          C('Contact', [A('fullName', 'String'), A('email', 'Email', tags={'unique': True}),
                        A('phone', 'String', '0..1', tags={'max_length': 30})], abstract=True),
          C('Organization', [A('name', 'String', tags={'unique': True}), A('domain', 'String', '0..1')]),
          C('Customer', [], parent='Contact'),
          C('Agent', [A('active', 'Boolean', default=True)], parent='Contact'),
          C('Team', [A('name', 'String', tags={'max_length': 60, 'unique': True})]),
          C('SlaPolicy', [A('name', 'String'), A('priority', 'TicketPriority'),
                          A('firstResponseHours', 'Integer'), A('resolutionHours', 'Integer')],
            doc='Service level agreement: maximum response and resolution times.',
            tags={'verbose_name': 'SLA policy', 'verbose_name_plural': 'SLA policies'}),
          C('Ticket', [A('subject', 'String'), A('description', 'Text'),
                       A('priority', 'TicketPriority', default='normal'), A('status', 'TicketStatus', default='new'),
                       A('channel', 'Channel', default='web'), auto_now_add(),
                       A('updatedAt', 'DateTime', tags={'auto_now': True}), A('dueAt', 'DateTime', '0..1')],
            tags={'ordering': '-createdAt'}),
          C('TicketMessage', [A('body', 'Text'), A('internal', 'Boolean', default=False,
                                                   doc='Internal notes are only visible to agents.'),
                              auto_now_add()]),
          C('Attachment', [A('fileName', 'String'), A('file', 'File'), A('size', 'Integer')]),
      ],
      relations=[
          R(('Customer', 'customers', '*'), ('Organization', 'organization', '0..1')),
          R(('Agent', 'agents', '*'), ('Team', 'teams', '*')),
          R(('Ticket', 'requestedTickets', '*'), ('Customer', 'requester', '1')),
          R(('Ticket', 'assignedTickets', '*'), ('Agent', 'assignee', '0..1')),
          R(('Ticket', 'tickets', '*'), ('Team', 'team', '0..1')),
          R(('Ticket', 'tickets', '*'), ('SlaPolicy', 'sla', '0..1')),
          R(('Ticket', 'ticket', '1'), ('TicketMessage', 'messages', '*'), composite=True),
          R(('TicketMessage', 'messages', '*'), ('Agent', 'agent', '0..1')),
          R(('TicketMessage', 'message', '1'), ('Attachment', 'attachments', '*'), composite=True),
      ],
      summary='Abstract base class with relationships in subclasses, file field, three enumerations'),
]


# =================================================================== index
def mermaid_operation(operation):
    """Mermaid line of an operation: ``+lateFee(Integer days) Real``."""
    def typed(parameter, name=''):
        text = ' '.join(part for part in ((parameter.attr_type or '').split('(')[0], name) if part)
        return text + ('' if parameter.multiplicity == '1' else ' [%s]' % parameter.multiplicity)
    visibility = {'public': '+', 'private': '-', 'protected': '#', 'package': '~'}.get(operation.visibility, '+')
    line = '%s%s(%s)%s%s' % (visibility, operation.name,
                             ', '.join(typed(p, p.name) for p in operation.parameters),
                             '$' if operation.is_static else '', '*' if operation.is_abstract else '')
    return line + (' ' + typed(operation.return_type) if operation.return_type is not None else '')


def mermaid(project):
    """Mermaid class diagram of a project, as read by uml2fmw."""
    lines = ['classDiagram']
    for enumeration in project.enumerations:
        lines.append('    class %s {' % enumeration.name)
        lines.append('        <<enumeration>>')
        lines.extend('        %s' % literal.name for literal in enumeration.literals)
        lines.append('    }')
    for classe in project.classes:
        lines.append('    class %s {' % classe.name)
        if classe.is_abstract:
            lines.append('        <<abstract>>')
        for attribute in classe.attributes.plain_attributes:
            multiplicity = '' if attribute.multiplicity == '1' else ' [%s]' % attribute.multiplicity
            type_name = (attribute.attr_type or '').split('(')[0]
            lines.append('        +%s %s%s' % (type_name, attribute.name, multiplicity))
        lines.extend('        ' + mermaid_operation(operation) for operation in classe.operations)
        lines.append('    }')
    for classe in project.classes:
        for parent in classe.parents:
            lines.append('    %s <|-- %s' % (parent.name, classe.name))
    for association in project.associations:
        source, target = project.classes[association.from_id].name, project.classes[association.to_id].name
        source_end, target_end = association.source, association.target
        label = target_end.name or association.name
        label = ' : %s' % label if label else ''
        if target_end.is_composite:      # source is the whole
            line = '%s "%s" *-- "%s" %s%s' % (source, source_end.multiplicity, target_end.multiplicity, target, label)
        elif source_end.is_composite:    # target is the whole
            line = '%s "%s" *-- "%s" %s%s' % (target, target_end.multiplicity, source_end.multiplicity, source, label)
        else:
            line = '%s "%s" --> "%s" %s%s' % (source, source_end.multiplicity, target_end.multiplicity, target, label)
        lines.append('    ' + line)
    return '\n'.join(lines)


# ============================================================ Markdown form
MODEL_TAGS = ('roles', 'view_roles', 'create_roles', 'update_roles', 'delete_roles')


def native(value):
    """A tagged value in the YAML type that reads back as the same text ('true', '200' -> True, 200)."""
    if value in ('true', 'false'):
        return value == 'true'
    if re.match(r'^(0|-?[1-9][0-9]*)$', value or ''):
        return int(value)
    return value


def type_options(attribute):
    """(Mermaid type name, tagged values replacing the arguments of the type: String(50) -> max_length=50)."""
    base, args = normalize_type(attribute.attr_type)
    tags = {}
    field_class = TYPE_MAP.get(base)
    if field_class in MAX_LENGTH_FIELDS and args and args[0].isdigit():
        tags['max_length'] = args[0]
    if field_class == 'DecimalField' and args and args[0].isdigit():
        tags['max_digits'] = args[0]
        if len(args) > 1 and args[1].isdigit():
            tags['decimal_places'] = args[1]
    return re.sub(r'[^\w.:]', '', (attribute.attr_type or '').split('(')[0]) or 'String', tags


def description(element, extra=None):
    """Metadata entry (documentation, stereotypes, tagged values) of a model element."""
    entry = {}
    if element.documentation.strip():
        entry['documentation'] = element.documentation.strip()
    if len(element.stereotypes):
        entry['stereotypes'] = list(element.stereotypes.names)
    for tagged_value in element.tagged_values:
        entry[tagged_value.name] = native(tagged_value.value)
    entry.update(extra or {})
    return entry


def markdown_model(project):
    """The model as Markdown: a Mermaid class diagram with a label on every association and its metadata block."""
    lines = ['classDiagram']
    classes = {}
    for enumeration in project.enumerations:
        lines += ['    class %s {' % enumeration.name, '        <<enumeration>>']
        lines += ['        %s' % literal.name for literal in enumeration.literals] + ['    }']
    datatypes = sorted(set(a.attr_type for c in project.classes for a in c.attributes.plain_attributes
                           if a.type_kind == 'datatype'))
    for name in datatypes:
        lines += ['    class %s {' % name, '        <<datatype>>', '    }']
    for classe in project.classes:
        lines.append('    class %s {' % classe.name)
        if classe.is_abstract:
            lines.append('        <<abstract>>')
        entries = {}
        for attribute in classe.attributes.plain_attributes:
            if attribute.is_derived:
                continue
            type_name, type_tags = type_options(attribute)
            multiplicity = '' if attribute.multiplicity == '1' else ' [%s]' % attribute.multiplicity
            lines.append('        +%s %s%s%s' % (type_name, attribute.name, multiplicity,
                                                 '$' if attribute.is_static else ''))
            extra = dict(type_tags)
            if attribute.is_id:
                extra['primary_key'] = True
            if attribute.default_literal is not None:
                extra['default'] = attribute.default_literal
            elif attribute.default is not None:
                extra['default'] = native(attribute.default)
            entry = description(attribute, extra)
            if entry:
                entries[attribute.name] = entry
        lines.extend('        ' + mermaid_operation(operation) for operation in classe.operations)
        lines.append('    }')
        entry = description(classe)
        if entries:
            entry['attributes'] = entries
        if entry:
            classes[classe.name] = entry
    for enumeration in project.enumerations:
        if enumeration.documentation.strip():
            classes[enumeration.name] = {'documentation': enumeration.documentation.strip()}
    for classe in project.classes:
        for parent in classe.parents:
            lines.append('    %s <|-- %s' % (parent.name, classe.name))
    associations = {}
    for association in project.associations:
        source, target = project.classes[association.from_id].name, project.classes[association.to_id].name
        operator = '-->'
        if association.target.is_composite:
            operator = '*--'
        elif association.source.is_composite:
            operator = '--*'
        elif association.target.aggregation == 'shared':
            operator = 'o--'
        elif association.source.aggregation == 'shared':
            operator = '--o'
        label = ' : %s' % association.target.name if association.target.name else ''
        lines.append('    %s "%s" %s "%s" %s%s' % (
            source, association.source.multiplicity, operator, association.target.multiplicity, target, label))
        entry = association_description(association)
        if entry:
            role = association.target.name
            associations['%s.%s' % (source, role) if role else '%s->%s' % (source, target)] = entry
    metadata = {'project': project.name}
    if project.author:
        metadata['author'] = project.author
    if project.documentation.strip():
        metadata['documentation'] = project.documentation.strip()
    for name in MODEL_TAGS:
        if project.tagged_values.value(name):
            metadata[name] = [part.strip() for part in project.tagged_values.value(name).split(',') if part.strip()]
    if classes:
        metadata['classes'] = classes
    if associations:
        metadata['associations'] = associations
    block = yaml.safe_dump(metadata, sort_keys=False, allow_unicode=True, default_flow_style=None, width=110)
    return '# %s\n\n```mermaid\n%s\n```\n\n```yaml uml2fmw\n%s```\n' % (project.name, '\n'.join(lines), block)


def association_description(association):
    """Metadata entry of an association: the tagged values of the association and of the end it points to."""
    entry = {}
    documentation = (association.documentation or association.target.documentation).strip()
    if documentation:
        entry['documentation'] = documentation
    if len(association.stereotypes):
        entry['stereotypes'] = list(association.stereotypes.names)
    if association.source.name:
        entry['inverse'] = association.source.name
    for tagged_value in list(association.target.tagged_values) + list(association.tagged_values):
        entry.setdefault(tagged_value.name, native(tagged_value.value))
    return entry


def permissions_table(project):
    """Markdown table of the roles allowed to do each action, for models that declare their roles."""
    if not project.tagged_values.value('roles'):
        return ''
    schema = Schema(project)
    return 'Roles: %s (`admin` can do everything). Permissions:\n\n%s\n\n' % (
        ', '.join('`%s`' % role for role in schema.access.role_names), schema.permission_table)


def index(files):
    described = dict((m.file, m) for m in EXAMPLES)
    rows, sections = [], []
    for name in files:
        path = os.path.join(EXAMPLES_DIR, name)
        project = load_project(path)
        stem = os.path.splitext(name)[0]
        model = described.get(stem)
        summary = model.summary if model else 'Handwritten example, see the comments in the file'
        rows.append('| [%s](#%s) | [`%s`](%s) | %s | %d | %s |' % (
            project.name, project.package.replace('_', '-'), name, name, project.source_format,
            len(project.classes), summary))
        sections.append('## %s\n\n%s\n\n```bash\numl2fmw examples/%s --framework django\n'
                        'uml2fmw examples/%s --framework fastapi\numl2fmw examples/%s --framework spring\n```\n\n'
                        '%s```mermaid\n%s\n```\n'
                        % (project.name, project.documentation or (model.doc if model else ''), name, name, name,
                           permissions_table(project), mermaid(project)))
    return ('# Example models\n\n'
            'UML class models of different kinds of systems, ready to be generated with uml2fmw. They are written in '
            'the dialects of different tools (Eclipse Papyrus and Enterprise Architect XMI, Visual Paradigm XML), and '
            'each one exercises different parts of the mapping (see [docs/mapping.md](../docs/mapping.md)). Some '
            'declare their own roles and permissions (see [docs/security.md](../docs/security.md)).\n\n'
            'The diagrams below are drawn from what uml2fmw reads from each file. The files (except `library.uml`) '
            'and this page are generated by `tools/build_examples.py`: edit that script, not the files.\n\n'
            'A model can also be a Markdown file with Mermaid class diagrams: see [`library.md`](library.md), which '
            'has two diagrams and shows the `yaml uml2fmw` block for what Mermaid cannot express (see '
            '[docs/usage.md](../docs/usage.md)).\n\n'
            '| Example | File | Format | Classes | Highlights |\n| --- | --- | --- | --- | --- |\n%s\n\n%s'
            % ('\n'.join(rows), '\n'.join(sections)))


def build():
    """{path: content} of every generated file."""
    contents = {}
    for model in EXAMPLES:
        writer = DIALECTS[model.dialect](model)
        contents[os.path.join(EXAMPLES_DIR, model.file + writer.extension)] = writer.write()
    return contents


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--check', action='store_true', help='fail if the files are not up to date')
    args = parser.parse_args(argv)

    contents = build()
    outdated = []
    for path, content in sorted(contents.items()):
        current = open(path, encoding='utf-8').read() if os.path.exists(path) else None
        if current != content:
            outdated.append(path)
            if not args.check:
                with open(path, 'w', encoding='utf-8', newline='\n') as stream:
                    stream.write(content)

    files = sorted(f for f in os.listdir(EXAMPLES_DIR) if f.endswith(('.uml', '.xmi', '.xml')))
    readme = os.path.join(EXAMPLES_DIR, 'README.md')
    content = index(files)
    current = open(readme, encoding='utf-8').read() if os.path.exists(readme) else None
    if current != content:
        outdated.append(readme)
        if not args.check:
            with open(readme, 'w', encoding='utf-8', newline='\n') as stream:
                stream.write(content)

    if args.check and outdated:
        print('Not up to date (run tools/build_examples.py):\n  ' + '\n  '.join(outdated))
        return 1
    print('%d files %s.' % (len(outdated), 'to update' if args.check else 'written'))
    return 0


if __name__ == '__main__':
    sys.exit(main())
