# -*- coding: utf-8 -*-
"""Readers that build a :class:`~uml2fmw.models.Project` from UML model files.

The format is detected from the content of the file, not from its extension:

* XMI 2.x (``.xmi``, ``.uml``, ``.xml``) -- see :mod:`uml2fmw.readers.xmi`;
* Visual Paradigm XML export -- see :mod:`uml2fmw.readers.visual_paradigm`.
"""

from lxml import etree

from . import visual_paradigm, xmi
from .xmi import UnsupportedXmiError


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


def load_project(path):
    """Read the UML model in ``path`` and return a :class:`~uml2fmw.models.Project`."""
    root = parse_xml(path)
    reader = {'xmi': xmi, 'visual_paradigm': visual_paradigm}[detect_format(root)]
    return reader.read(root, path)


__all__ = ['UnsupportedFormatError', 'UnsupportedXmiError', 'detect_format', 'load_project', 'parse_xml']
