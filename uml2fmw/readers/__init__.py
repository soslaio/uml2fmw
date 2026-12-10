# -*- coding: utf-8 -*-
"""Readers that build a :class:`~uml2fmw.models.Project` from UML model files.

The format is detected from the content of the file, not from its extension:

* XMI 2.x (``.xmi``, ``.uml``, ``.xml``) -- see :mod:`uml2fmw.readers.xmi`;
* Visual Paradigm XML export -- see :mod:`uml2fmw.readers.visual_paradigm`;
* Markdown files with Mermaid class diagrams (``.md``) -- see :mod:`uml2fmw.readers.mermaid`.
"""

import os

from lxml import etree

from . import mermaid, visual_paradigm, xmi
from .mermaid import MermaidError
from .xmi import UnsupportedXmiError


FORMAT_NAMES = {'xmi': 'XMI 2.x', 'visual_paradigm': 'Visual Paradigm XML'}


class UnsupportedFormatError(ValueError):
    """The file isn't in a supported UML format."""


def parse_xml(path):
    """Parse an XML file without resolving external entities or accessing the network."""
    parser = etree.XMLParser(resolve_entities=False, no_network=True, remove_comments=True,
                             remove_pis=True, huge_tree=True)
    return etree.parse(path, parser).getroot()


def detect_format(root):
    """Name of the reader module able to read the document ('xmi' or 'visual_paradigm')."""
    if visual_paradigm.is_visual_paradigm(root):
        return 'visual_paradigm'
    if xmi.is_xmi(root):
        return 'xmi'
    raise UnsupportedFormatError(
        'Unknown model format (root element <%s>). Expected an XMI 2.x file or a Visual Paradigm '
        'XML export.' % xmi.local_name(root.tag))


def is_markdown(data):
    """Whether the bytes of a model file are a Markdown document rather than XML.

    A file with a fenced ``mermaid`` block is Markdown even if it starts with HTML; otherwise, only a file that
    does not start with ``<`` is (it then fails with the list of supported formats).
    """
    if mermaid.has_mermaid_fence(data):
        return True
    return not data.lstrip(b'\xef\xbb\xbf \t\r\n').startswith(b'<')


def load_project(path, diagram=None):
    """Read the UML model in ``path`` and return a :class:`~uml2fmw.models.Project`.

    ``diagram`` chooses the class diagram (position or title) of a Markdown file that has more than one; it is an
    error for the other formats.
    """
    with open(path, 'rb') as stream:
        data = stream.read()
    if is_markdown(data):
        try:
            text = data.decode('utf-8-sig')
        except UnicodeDecodeError as error:
            raise UnsupportedFormatError('"%s" is not a UTF-8 text file: %s' % (os.path.basename(path), error))
        return mermaid.read(text, path, diagram)
    root = parse_xml(path)
    name = detect_format(root)
    if diagram not in (None, ''):
        raise UnsupportedFormatError(
            'The --diagram option only applies to Markdown files with Mermaid class diagrams, but "%s" was read as '
            '%s.' % (os.path.basename(path), FORMAT_NAMES[name]))
    reader = {'xmi': xmi, 'visual_paradigm': visual_paradigm}[name]
    return reader.read(root, path)


__all__ = ['MermaidError', 'UnsupportedFormatError', 'UnsupportedXmiError', 'detect_format', 'is_markdown',
           'load_project', 'parse_xml']
