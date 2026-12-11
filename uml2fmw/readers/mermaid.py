# -*- coding: utf-8 -*-
"""Reader for Mermaid class diagrams written in Markdown files.

A Markdown file is read in three steps:

1. :func:`scan` finds the fenced blocks: ``mermaid`` blocks holding a ``classDiagram`` and the ``yaml uml2fmw``
   blocks that follow them (the metadata Mermaid has no syntax for: tagged values, roles, documentation...);
2. one diagram is chosen (:func:`choose`);
3. :class:`DiagramReader` turns its lines into classes, enumerations and relationships, and applies the metadata.

Only the part of the Mermaid syntax that describes a model is understood. Syntax that only changes how the
diagram looks is ignored, and syntax that would change the model but is not supported is an error that names the
line (:class:`MermaidError`).
"""

import logging
import os
import re
from collections import OrderedDict

import yaml

from ..containers import ListBase
from ..models import (Association, AssociationEnd, Attribute, Classe, Enumeration, EnumerationLiteral,
                      Generalization, Operation, Operations, Parameter, Project, Stereotype, Stereotypes, TaggedValue,
                      TaggedValues, parse_multiplicity)

logger = logging.getLogger(__name__)

FORMAT_NAME = 'Mermaid class diagram'

#: Keys of the metadata block that are not tagged values of the model.
MODEL_KEYS = ('project', 'author', 'documentation', 'classes', 'associations')
#: Tagged values of the model that the metadata block accepts.
MODEL_TAGGED_VALUES = ('roles', 'view_roles', 'create_roles', 'update_roles', 'delete_roles', 'package')
#: Keys of a class that are not tagged values.
CLASS_KEYS = ('documentation', 'stereotypes', 'attributes')
#: Keys of an attribute that are not tagged values.
ATTRIBUTE_KEYS = ('documentation', 'stereotypes')
#: Keys of an association that are not tagged values.
ASSOCIATION_KEYS = ('inverse', 'documentation', 'stereotypes')


class MermaidError(ValueError):
    """The Markdown file has no usable Mermaid class diagram."""


# ------------------------------------------------------------------- scanning
FENCE = re.compile(r'^( {0,3})(`{3,}|~{3,})\s*(.*?)\s*$')
HEADING = re.compile(r'^ {0,3}#\s+(.+?)(?:\s+#+)?\s*$')
CLASS_DIAGRAM = re.compile(r'^classDiagram(?:-v2)?$')


class Block(object):
    """A fenced block: its info string words, the line of its opening fence and its lines with their numbers."""

    def __init__(self, words, line, lines):
        self.words = words
        self.line = line
        self.lines = lines

    @property
    def is_mermaid(self):
        return bool(self.words) and self.words[0].lower() == 'mermaid'

    @property
    def is_metadata(self):
        return [w.lower() for w in self.words[:2]] == ['yaml', 'uml2fmw']


class Diagram(object):
    """A class diagram of a Markdown file with its (optional) metadata block."""

    def __init__(self, position, title, block, statements):
        self.position = position
        self.title = title
        self.line = block.line
        self.statements = statements
        self.metadata_block = None

    def __str__(self):
        return '%d. %s (line %d)' % (self.position, self.title or '(untitled)', self.line)


def has_mermaid_fence(data):
    """Whether the bytes of a file contain a fenced ``mermaid`` block (cheap check used to detect the format)."""
    return re.search(rb'^ {0,3}(?:`{3,}|~{3,})\s*mermaid', data, re.MULTILINE | re.IGNORECASE) is not None


def blocks_of(text):
    """Fenced blocks of a Markdown text and its first level-one heading."""
    lines = text.splitlines()
    blocks, heading, i = [], None, 0
    while i < len(lines):
        match = FENCE.match(lines[i])
        if match is None or (match.group(2)[0] == '`' and '`' in match.group(3)):
            if match is None and heading is None:
                found = HEADING.match(lines[i])
                heading = found.group(1) if found else None
            i += 1
            continue
        fence = match.group(2)
        closing = re.compile(r'^ {0,3}%s{%d,}\s*$' % (re.escape(fence[0]), len(fence)))
        body, j = [], i + 1
        while j < len(lines) and not closing.match(lines[j]):
            body.append((j + 1, lines[j]))
            j += 1
        blocks.append(Block(match.group(3).split(), i + 1, body))
        i = j + 1
    return blocks, heading


def _class_diagram(block, position):
    """The :class:`Diagram` of a ``mermaid`` block, or ``None`` when it is another kind of diagram."""
    lines, k, title = block.lines, 0, None
    while k < len(lines) and not lines[k][1].strip():
        k += 1
    if k < len(lines) and lines[k][1].strip() == '---':  # front matter
        end = k + 1
        while end < len(lines) and lines[end][1].strip() != '---':
            end += 1
        if end >= len(lines):
            return None
        try:
            front = yaml.safe_load('\n'.join(text for _, text in lines[k + 1:end]))
        except yaml.YAMLError:
            front = None
        if isinstance(front, dict) and front.get('title') is not None:
            title = str(front['title']).strip()
        k = end + 1
    while k < len(lines) and (not lines[k][1].strip() or lines[k][1].strip().startswith('%%')):
        k += 1
    if k >= len(lines) or not CLASS_DIAGRAM.match(lines[k][1].strip()):
        return None
    return Diagram(position, title, block, lines[k + 1:])


def scan(text, source='the file'):
    """Class diagrams of a Markdown text (with their metadata blocks) and the first heading."""
    blocks, heading = blocks_of(text)
    diagrams = []
    for block in blocks:
        if block.is_mermaid:
            diagram = _class_diagram(block, len(diagrams) + 1)
            if diagram is not None:
                diagrams.append(diagram)
        elif block.is_metadata:
            if not diagrams:
                raise MermaidError('%s, line %d: the "yaml uml2fmw" block comes before any Mermaid class diagram; '
                                   'it must follow the diagram it describes.' % (source, block.line))
            if diagrams[-1].metadata_block is not None:
                raise MermaidError('%s, line %d: the diagram at line %d already has a "yaml uml2fmw" block (line %d).'
                                   % (source, block.line, diagrams[-1].line, diagrams[-1].metadata_block.line))
            diagrams[-1].metadata_block = block
    return diagrams, heading


def choose(diagrams, diagram, source='the file'):
    """The diagram selected by ``diagram`` (position or title); required when there is more than one."""
    if not diagrams:
        raise MermaidError('%s has no Mermaid class diagram (a fenced "mermaid" block starting with classDiagram). '
                           'Supported model formats: XMI 2.x, Visual Paradigm XML and Markdown with Mermaid class '
                           'diagrams.' % source)
    listing = '\n'.join('  %s' % item for item in diagrams)
    if diagram is None or str(diagram).strip() == '':
        if len(diagrams) == 1:
            return diagrams[0]
        raise MermaidError('%s has %d class diagrams; choose one with --diagram (position or title):\n%s'
                           % (source, len(diagrams), listing))
    wanted = str(diagram).strip()
    if wanted.isdigit():
        if 1 <= int(wanted) <= len(diagrams):
            return diagrams[int(wanted) - 1]
    else:
        found = [d for d in diagrams if d.title and d.title.lower() == wanted.lower()]
        if len(found) == 1:
            return found[0]
        if len(found) > 1:
            raise MermaidError('%d diagrams of %s are titled "%s"; choose one by position:\n%s'
                               % (len(found), source, wanted, listing))
    raise MermaidError('%s has no class diagram "%s". Available:\n%s' % (source, wanted, listing))


# -------------------------------------------------------------------- parsing
NAME = r'\w+'
COMMENT = re.compile(r'^%%')
PRESENTATION = re.compile(r'^(?:direction|classDef|style|cssClass|click|link|callback|accTitle)\b')
ACC_DESCR = re.compile(r'^accDescr\b')
NOTE_FOR = re.compile(r'^note\s+for\s+(%s)\s+"(.*)"$' % NAME)
NOTE = re.compile(r'^note\b')
NAMESPACE = re.compile(r'^namespace\b')
CLASS = re.compile(r'^class\s+(?P<name>%s)(?P<generic>~[^~]*~)?(?:\[\s*"(?P<label>[^"]*)"\s*\])?'
                   r'(?::{3}[\w-]+)?\s*(?P<open>\{)?\s*(?P<close>\})?$' % NAME)
ANNOTATION = re.compile(r'^<<\s*([\w-]+)\s*>>$')
ANNOTATION_LINE = re.compile(r'^<<\s*([\w-]+)\s*>>\s+(%s)$' % NAME)
ARROW = (r'<\|--|--\|>|\*--|--\*|o--|--o|<-->|-->|<--|--|<\|\.\.|\.\.\|>|\.\.>|<\.\.|\.\.|\(\)--|--\(\)')
RELATIONSHIP = re.compile(r'^(?P<a>%s)\s*(?:"(?P<ma>[^"]*)"\s*)?(?P<arrow>%s)\s*(?:"(?P<mb>[^"]*)"\s*)?'
                          r'(?P<b>%s)\s*(?::\s*(?P<label>.*?))?\s*$' % (NAME, ARROW, NAME))
ONE_LINE_MEMBER = re.compile(r'^(%s)\s*:\s*(.+)$' % NAME)
MEMBER = re.compile(r'^(?P<visibility>[+\-#~])?\s*(?P<type>[\w.:]+)\s+(?P<name>\w+)\s*(?:\[(?P<mult>[^\]]*)\])?'
                    r'\s*(?P<static>\$)?$')
#: UML notation of an attribute or parameter, ``name: Type`` (Mermaid accepts it as well as ``Type name``).
UML_MEMBER = re.compile(r'^(?P<visibility>[+\-#~])?\s*(?P<name>\w+)\s*:(?!:)\s*(?P<type>[\w.:]+)\s*(?P<rest>.*)$')
LITERAL = re.compile(r'^[+\-#~]?\s*([^\s(][^()]*?)\s*$')   # free text, as in Mermaid: "on loan"
GENERIC = re.compile(r'\w~[^~\s]+~')   # List~int~ (a leading ~ is the package visibility)
COLLECTIONS = ('List', 'Set', 'Collection', 'Iterable', 'Sequence', 'Array', 'ArrayList', 'LinkedList', 'HashSet',
               'TreeSet', 'SortedSet', 'Queue', 'Deque', 'Vector')
#: ``List~Type~ name`` (or ``List~Type~`` alone, as a return type): a collection of ``Type``.
COLLECTION = re.compile(r'\b(?:%s)~(?P<type>[\w.:]+)~(?:\s+(?P<name>\w+)\b)?' % '|'.join(COLLECTIONS), re.I)
TYPE_WITH_ARGUMENTS = re.compile(r'^[+\-#~]?\s*[\w.:]+\s*\(\s*\d[\d\s,]*\)\s+\w+')   # String(50) name
METHOD = re.compile(r'^(?P<visibility>[+\-#~])?\s*(?P<name>\w+)\s*\((?P<parameters>[^()]*)\)\s*(?P<static>\$)?'
                    r'(?P<abstract>\*)?\s*(?::\s*)?(?P<returns>[\w.:]+(?:\s*\[[^\]]*\])?)?\s*(?P<static_after>\$)?'
                    r'(?P<abstract_after>\*)?$')
PARAMETER = re.compile(r'^(?:(?P<type>[\w.:]+)\s+)?(?P<name>\w+)\s*(?:\[(?P<mult>[^\]]*)\])?$')
RETURN_TYPE = re.compile(r'^(?P<type>[\w.:]+)\s*(?:\[(?P<mult>[^\]]*)\])?$')
VISIBILITIES = {'+': 'public', '-': 'private', '#': 'protected', '~': 'package'}
MULTIPLICITY_WORDS = {'many': '*', 'n': '*', '0..n': '0..*', '1..n': '1..*'}
MULTIPLICITY = re.compile(r'^(?:\*|\d+(?:\.\.(?:\d+|\*))?)$')
ENUMERATION_ANNOTATIONS = ('enumeration', 'enum')
DATATYPE_ANNOTATION = 'datatype'

#: Generalization arrows; the value tells whether the class written first is the parent.
GENERALIZATION_ARROWS = {'<|--': True, '--|>': False}
DOTTED_ARROWS = ('<|..', '..|>', '..>', '<..', '..', '()--', '--()')


class ClassInfo(object):
    """A class (or enumeration) as written in the diagram."""

    def __init__(self, name, line):
        self.name = name
        self.line = line
        self.members = []      # (line, text)
        self.annotations = []  # names
        self.note = ''

    @property
    def is_enumeration(self):
        return any(a.lower() in ENUMERATION_ANNOTATIONS for a in self.annotations)

    @property
    def is_datatype(self):
        return any(a.lower() == DATATYPE_ANNOTATION for a in self.annotations)

    @property
    def is_abstract(self):
        return any(a.lower() == 'abstract' for a in self.annotations)

    @property
    def stereotypes(self):
        return [a for a in self.annotations
                if a.lower() not in ENUMERATION_ANNOTATIONS + (DATATYPE_ANNOTATION, 'abstract')]


class Relationship(object):
    """A relationship of the diagram, already oriented: ``source`` navigates to ``target``."""

    def __init__(self, line, kind, source, target, source_multiplicity, target_multiplicity, label,
                 source_aggregation='none', target_aggregation='none'):
        self.line = line
        self.kind = kind
        self.source = source
        self.target = target
        self.source_multiplicity = source_multiplicity
        self.target_multiplicity = target_multiplicity
        self.label = label
        self.source_aggregation = source_aggregation
        self.target_aggregation = target_aggregation


def text_of(value):
    """Text form of a YAML value, as a tagged value of an XMI model would have it."""
    if value is True:
        return 'true'
    if value is False:
        return 'false'
    if value is None:
        return ''
    if isinstance(value, (list, tuple)):
        return ', '.join(text_of(item) for item in value)
    return str(value)


class DiagramReader(object):
    """Builds a :class:`~uml2fmw.models.Project` from one diagram."""

    def __init__(self, diagram, source, heading=None, path=None):
        self.diagram = diagram
        self.source = source
        self.heading = heading
        self.path = path
        self.classes = OrderedDict()
        self.relationships = []
        self.generalizations = []   # (line, parent name, child name)

    # ---------------------------------------------------------------- errors
    def fail(self, line, message):
        raise MermaidError('%s, line %d: %s' % (self.source, line, message))

    def warn(self, line, message):
        logger.warning('%s, line %d: %s', self.source, line, message)

    def declare(self, name, line):
        if name not in self.classes:
            self.classes[name] = ClassInfo(name, line)
        return self.classes[name]

    # ---------------------------------------------------------------- parsing
    def parse(self):
        current = None
        skipping_description = False
        for line, raw in self.diagram.statements:
            text = raw.strip()
            if skipping_description:
                skipping_description = text != '}'
                continue
            if current is not None:
                if text == '}':
                    current = None
                elif text and not COMMENT.match(text):
                    annotation = ANNOTATION.match(text)
                    if annotation:
                        current.annotations.append(annotation.group(1))
                    else:
                        current.members.append((line, text))
                continue
            if not text or COMMENT.match(text):
                continue
            current, skipping_description = self.statement(line, text)

    def statement(self, line, text):
        """Interpret a statement outside a class body. Returns (class whose body opens, skipping a description)."""
        if ACC_DESCR.match(text):
            return None, text.endswith('{')
        if PRESENTATION.match(text):
            return None, False
        if NAMESPACE.match(text):
            self.fail(line, 'namespaces are not supported; declare the classes outside of any namespace.')
        found = NOTE_FOR.match(text)
        if found:
            info = self.declare(found.group(1), line)
            info.note = found.group(2).replace('\\n', '\n').strip()
            return None, False
        if NOTE.match(text):
            return None, False
        found = CLASS.match(text)
        if found:
            if found.group('generic'):
                self.fail(line, 'generic classes (%s) are not supported.' % found.group('generic'))
            info = self.declare(found.group('name'), line)
            return (info if found.group('open') and not found.group('close') else None), False
        found = ANNOTATION_LINE.match(text)
        if found:
            self.declare(found.group(2), line).annotations.append(found.group(1))
            return None, False
        found = RELATIONSHIP.match(text)
        if found:
            self.relationship(line, found)
            return None, False
        found = ONE_LINE_MEMBER.match(text)
        if found:
            info = self.declare(found.group(1), line)
            annotation = ANNOTATION.match(found.group(2).strip())
            if annotation:
                info.annotations.append(annotation.group(1))
            else:
                info.members.append((line, found.group(2).strip()))
            return None, False
        if GENERIC.search(text):
            self.fail(line, 'generics (~T~) are not supported, except collections such as List~Type~: "%s"' % text)
        self.fail(line, 'not recognized: "%s". Supported: class, members, <<annotations>>, relationships '
                        '(<|-- *-- o-- --> --).' % text)

    def multiplicity(self, line, text):
        """(lower, upper) of a quoted multiplicity (None means 1)."""
        if text is None or not text.strip():
            return (1, 1)
        value = text.strip()
        value = MULTIPLICITY_WORDS.get(value.lower(), value)
        if not MULTIPLICITY.match(value):
            self.fail(line, 'invalid multiplicity "%s" (use 1, 0..1, *, 1..*, many...).' % text)
        return parse_multiplicity(value)

    def relationship(self, line, found):
        first, second, arrow = found.group('a'), found.group('b'), found.group('arrow')
        self.declare(first, line)
        self.declare(second, line)
        if arrow in DOTTED_ARROWS:
            self.warn(line, 'ignored "%s %s %s": dependencies, realizations and lollipops are not part of the model.'
                      % (first, arrow, second))
            return
        if arrow in GENERALIZATION_ARROWS:
            parent, child = (first, second) if GENERALIZATION_ARROWS[arrow] else (second, first)
            self.generalizations.append((line, parent, child))
            return
        first_multiplicity = self.multiplicity(line, found.group('ma'))
        second_multiplicity = self.multiplicity(line, found.group('mb'))
        label = (found.group('label') or '').strip()
        if arrow == '<--':   # the arrow points to the class written first
            relationship = Relationship(line, 'association', second, first, second_multiplicity, first_multiplicity,
                                        label)
        else:
            relationship = Relationship(line, 'association', first, second, first_multiplicity, second_multiplicity,
                                        label)
            if arrow == '*--':
                relationship.target_aggregation = 'composite'
            elif arrow == '--*':
                relationship.source_aggregation = 'composite'
            elif arrow == 'o--':
                relationship.target_aggregation = 'shared'
            elif arrow == '--o':
                relationship.source_aggregation = 'shared'
        self.relationships.append(relationship)

    # ----------------------------------------------------------------- model
    @staticmethod
    def is_method(text):
        """Whether a member is a method (``String(50) name`` is a type with arguments, not a method)."""
        return '(' in text and not TYPE_WITH_ARGUMENTS.match(text)

    def type_reference(self, type_name, enumerations, datatypes):
        """(type id, type kind) of a type written in an operation: an enumeration, data type or class."""
        if type_name in enumerations:
            return type_name, 'enumeration'
        if type_name in datatypes:
            return type_name, 'datatype'
        if type_name in self.classes and not self.classes[type_name].is_enumeration:
            return type_name, 'class'
        return None, None

    def parameter(self, line, text, number, enumerations, datatypes, direction='in'):
        if direction == 'in':
            text = self.uml_style(text)
        found = (RETURN_TYPE if direction == 'return' else PARAMETER).match(text)
        if found is None:
            self.fail(line, 'invalid parameter "%s" of a method. Write it as "Type name" or "name".' % text)
        type_name = found.group('type')
        type_id, kind = self.type_reference(type_name, enumerations, datatypes) if type_name else (None, None)
        lower, upper = self.multiplicity(line, found.group('mult')) if found.group('mult') is not None else (1, 1)
        name = 'return' if direction == 'return' else found.group('name')
        return Parameter(name=name, attr_type=type_name, type_id=type_id, type_kind=kind, lower=lower, upper=upper,
                         direction=direction)

    @staticmethod
    def uml_style(text):
        """Write ``[+-#~]name: Type [multiplicity]`` as ``[+-#~]Type name [multiplicity]``."""
        found = UML_MEMBER.match(text)
        if found is None:
            return text
        return ('%s%s %s %s' % (found.group('visibility') or '', found.group('type'), found.group('name'),
                                found.group('rest'))).strip()

    @staticmethod
    def collections(text):
        """Write ``List~Type~ name`` as ``Type name [*]``: a collection is a many-valued member."""
        return COLLECTION.sub(lambda f: '%s %s [*]' % (f.group('type'), f.group('name') or '') if f.group('name')
                              else '%s [*]' % f.group('type'), text)

    def operation(self, info, line, text, enumerations, datatypes=()):
        text = self.collections(text)
        if GENERIC.search(text):
            self.fail(line, 'generics (~T~) are not supported, except collections such as List~Type~: "%s"' % text)
        found = METHOD.match(text)
        if found is None:
            self.fail(line, 'not a method: "%s". Write it as "[+-#~]name(Type parameter, ...) ReturnType", with $ '
                            'after it for a static method and * for an abstract one.' % text)
        parameters = ListBase()
        if found.group('parameters').strip():
            for number, part in enumerate(found.group('parameters').split(','), 1):
                parameters.append(self.parameter(line, part.strip(), number, enumerations, datatypes))
        return_type = (self.parameter(line, found.group('returns'), 0, enumerations, datatypes, 'return')
                       if found.group('returns') else None)
        return Operation(
            id='%s.%s' % (info.name, found.group('name')), name=found.group('name'), parameters=parameters,
            return_type=return_type, visibility=VISIBILITIES.get(found.group('visibility'), 'public'),
            is_static=bool(found.group('static') or found.group('static_after')),
            is_abstract=bool(found.group('abstract') or found.group('abstract_after')))

    def attribute(self, info, line, text, enumerations, datatypes=()):
        text = self.uml_style(self.collections(text))
        if GENERIC.search(text):
            self.fail(line, 'generics (~T~) are not supported, except collections such as List~Type~: "%s"' % text)
        if TYPE_WITH_ARGUMENTS.match(text):
            self.fail(line, '"%s" looks like a method to Mermaid. Write the type without arguments and put the '
                            'length in the metadata block (max_length, max_digits, decimal_places).' % text)
        found = MEMBER.match(text)
        if found is None:
            if re.match(r'^[+\-#~]?\s*\w+$', text):
                self.fail(line, 'attribute "%s" has no type; write it as "Type %s".' % (text, text.lstrip('+-#~ ')))
            self.fail(line, 'not an attribute: "%s". Write it as "[+-#~]Type name [multiplicity]".' % text)
        lower, upper = self.multiplicity(line, found.group('mult')) if found.group('mult') is not None else (1, 1)
        type_name = found.group('type')
        kind = 'enumeration' if type_name in enumerations else 'datatype' if type_name in datatypes else None
        return Attribute(
            id='%s.%s' % (info.name, found.group('name')), name=found.group('name'), attr_type=type_name,
            type_id=type_name if kind else None, type_kind=kind,
            lower=lower, upper=upper, is_static=bool(found.group('static')))

    def enumeration(self, info):
        literals = []
        for line, text in info.members:
            found = LITERAL.match(text)
            if found is None:
                self.fail(line, '"%s" is not a literal of the enumeration %s (methods are not supported).'
                          % (text, info.name))
            literals.append(EnumerationLiteral(id='%s.%s' % (info.name, found.group(1)), name=found.group(1)))
        return Enumeration(info.name, info.name, literals, documentation=info.note)

    def build(self):
        """Build the project and apply the metadata block."""
        metadata = self.metadata()
        enumerations = OrderedDict((n, self.enumeration(i)) for n, i in self.classes.items() if i.is_enumeration)
        datatypes = [name for name, info in self.classes.items() if info.is_datatype]
        classes = OrderedDict()
        for name, info in self.classes.items():
            if info.is_enumeration or info.is_datatype:
                continue
            attributes, operations = [], Operations()
            for line, text in info.members:
                if self.is_method(text):
                    operations.append(self.operation(info, line, text, enumerations, datatypes))
                else:
                    attributes.append(self.attribute(info, line, text, enumerations, datatypes))
            classe = Classe(id=name, name=name, is_abstract=info.is_abstract, documentation=info.note,
                            stereotypes=Stereotypes([Stereotype(name=s) for s in info.stereotypes]),
                            operations=operations)
            for attribute in attributes:
                classe.attributes.add(attribute)
            classes[name] = classe
        for line, parent, child in self.generalizations:
            if parent not in classes or child not in classes:
                self.fail(line, 'only classes can take part in a generalization (%s and %s).' % (parent, child))
        generalizations = [Generalization('%s->%s' % (child, parent), parent, child)
                           for _, parent, child in self.generalizations]
        associations = []
        for index, rel in enumerate(self.relationships, 1):
            for name in (rel.source, rel.target):
                if name not in classes:
                    self.fail(rel.line, '%s is an enumeration or a data type; type an attribute with it instead of '
                                        'drawing a relationship.' % name)
            slower, supper = rel.source_multiplicity
            tlower, tupper = rel.target_multiplicity
            source = AssociationEnd(rel.source, lower=slower, upper=supper, aggregation=rel.source_aggregation)
            target = AssociationEnd(rel.target, name=rel.label, lower=tlower, upper=tupper,
                                    aggregation=rel.target_aggregation, navigable=True)
            associations.append(Association('association-%d' % index, source, target))
        self.apply_metadata(metadata, classes, enumerations, associations)
        return metadata, classes, enumerations, generalizations, associations

    # --------------------------------------------------------------- metadata
    def metadata(self):
        block = self.diagram.metadata_block
        if block is None:
            return {}
        try:
            data = yaml.safe_load('\n'.join(text for _, text in block.lines))
        except yaml.YAMLError as error:
            mark = getattr(error, 'problem_mark', None)
            line = block.line + (mark.line + 1 if mark is not None else 0)
            problem = getattr(error, 'problem', None) or str(error)
            self.fail(line, 'the "yaml uml2fmw" block is not valid YAML: %s' % problem)
        if data is None:
            return {}
        if not isinstance(data, dict):
            self.fail(block.line, 'the "yaml uml2fmw" block must be a mapping (project, roles, classes...).')
        unknown = [key for key in data if key not in MODEL_KEYS + MODEL_TAGGED_VALUES]
        if unknown:
            self.fail(block.line, 'unknown key "%s" in the "yaml uml2fmw" block. Known keys: %s.'
                      % (unknown[0], ', '.join(MODEL_KEYS + MODEL_TAGGED_VALUES)))
        return data

    def section(self, data, key, where):
        value = data.get(key)
        if value is None:
            return {}
        if not isinstance(value, dict):
            self.fail(self.diagram.metadata_block.line, '"%s" in %s must be a mapping.' % (key, where))
        return value

    def tagged_values(self, entry, reserved, where):
        if entry is None:
            return {}
        if not isinstance(entry, dict):
            self.fail(self.diagram.metadata_block.line, '%s must be a mapping of tagged values.' % where)
        # YAML reads the key null as None (and on/off/yes/no as booleans); null is a tagged value of its own.
        return OrderedDict(('null' if k is None else str(k), v) for k, v in entry.items() if k not in reserved)

    def describe(self, element, entry, reserved, where):
        """Apply documentation, stereotypes and tagged values of a metadata entry to a model element."""
        if entry is None:
            return
        if not isinstance(entry, dict):
            self.fail(self.diagram.metadata_block.line, '%s must be a mapping.' % where)
        if entry.get('documentation') is not None:
            element.documentation = text_of(entry['documentation']).strip()
        names = entry.get('stereotypes') or []
        if not isinstance(names, list):
            self.fail(self.diagram.metadata_block.line, '"stereotypes" in %s must be a list.' % where)
        for name in names:
            if not element.stereotypes.has(text_of(name)):
                element.stereotypes.append(Stereotype(name=text_of(name)))
        for name, value in self.tagged_values(entry, reserved, where).items():
            element.tagged_values.add(TaggedValue(name, text_of(value)))

    def apply_metadata(self, data, classes, enumerations, associations):
        line = self.diagram.metadata_block.line if self.diagram.metadata_block else 0
        for name, entry in self.section(data, 'classes', 'the block').items():
            name = str(name)
            if name in enumerations:
                if isinstance(entry, dict) and entry.get('documentation') is not None:
                    enumerations[name].documentation = text_of(entry['documentation']).strip()
                continue
            if name not in classes:
                self.fail(line, 'the block describes the class "%s", which is not in the diagram.' % name)
            classe = classes[name]
            self.describe(classe, entry, CLASS_KEYS, 'class %s' % name)
            attributes = self.section(entry or {}, 'attributes', 'class %s' % name)
            for attribute_name, attribute_entry in attributes.items():
                attribute = classe.attributes.get(str(attribute_name))
                if attribute is None:
                    self.fail(line, 'the block describes the attribute "%s.%s", which is not in the diagram.'
                              % (name, attribute_name))
                self.describe(attribute, attribute_entry, ATTRIBUTE_KEYS, 'attribute %s.%s' % (name, attribute_name))
        self.apply_association_metadata(data, associations, line)

    def apply_association_metadata(self, data, associations, line):
        for key, entry in self.section(data, 'associations', 'the block').items():
            key = str(key)
            if '->' in key:
                source, target = [part.strip() for part in key.split('->', 1)]
                found = [a for a in associations if (a.source.class_id, a.target.class_id) == (source, target)
                         and not a.target.name]
            else:
                source, _, role = key.partition('.')
                found = [a for a in associations if a.source.class_id == source and a.target.name == role]
            if not found:
                self.fail(line, 'the block describes the association "%s", which is not in the diagram '
                                '(use Source.role or Source->Target for associations without a label).' % key)
            if len(found) > 1:
                self.fail(line, 'the association "%s" matches %d associations of the diagram; give them labels '
                                '(Source "1" --> "*" Target : role).' % (key, len(found)))
            association = found[0]
            if isinstance(entry, dict) and entry.get('inverse') is not None:
                association.source.name = text_of(entry['inverse']).strip()
            self.describe(association, entry, ASSOCIATION_KEYS, 'association %s' % key)

    # ----------------------------------------------------------------- project
    def read(self):
        self.parse()
        metadata, classes, enumerations, generalizations, associations = self.build()
        tagged_values = TaggedValues()
        for key in MODEL_TAGGED_VALUES:
            if metadata.get(key) is not None:
                tagged_values.add(TaggedValue(key, text_of(metadata[key])))
        name = (text_of(metadata.get('project')).strip() or self.diagram.title or self.heading
                or (os.path.splitext(os.path.basename(self.path))[0] if self.path else '') or 'project')
        return Project(
            name=name,
            author=text_of(metadata.get('author')).strip(),
            documentation=text_of(metadata.get('documentation')).strip(),
            tagged_values=tagged_values,
            classes=list(classes.values()),
            associations=associations,
            generalizations=generalizations,
            enumerations=list(enumerations.values()),
            source_format=FORMAT_NAME,
        )


def read(text, path=None, diagram=None):
    """Build a :class:`Project` from a Markdown text with Mermaid class diagrams.

    ``diagram`` is the position (starting at 1) or the title of the diagram to read; it is required when the
    text has more than one class diagram.
    """
    source = '"%s"' % os.path.basename(path) if path else 'the text'
    diagrams, heading = scan(text, source)
    selected = choose(diagrams, diagram, source)
    return DiagramReader(selected, source, heading, path).read()


__all__ = ['FORMAT_NAME', 'MermaidError', 'has_mermaid_fence', 'read', 'scan']
