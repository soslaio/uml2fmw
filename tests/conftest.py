# -*- coding: utf-8 -*-
import os

import pytest

from uml2fmw.models import (MANY, Association, AssociationEnd, Attribute, Attributes, Classe, Enumeration,
                            EnumerationLiteral, Generalization, Project, Stereotype, Stereotypes, TaggedValue,
                            TaggedValues)

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
FIXTURES = os.path.join(HERE, 'fixtures')
LIBRARY_XMI = os.path.join(ROOT, 'examples', 'library.uml')
EA_XMI = os.path.join(FIXTURES, 'enterprise_architect.xmi')
VP_XML = os.path.join(FIXTURES, 'visual_paradigm.xml')
XMI1 = os.path.join(FIXTURES, 'argouml_xmi1.xmi')
EDGE_XMI = os.path.join(FIXTURES, 'edge_cases.xmi')


@pytest.fixture
def write_xmi(tmp_path):
    """Write an XMI document with the given content inside <uml:Model> and return its path."""
    def write(content, after_model='', name='Test'):
        path = tmp_path / 'model.xmi'
        path.write_text(
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<xmi:XMI xmi:version="20131001" xmlns:xmi="http://www.omg.org/spec/XMI/20131001" '
            'xmlns:uml="http://www.eclipse.org/uml2/5.0.0/UML" xmlns:P="http:///schemas/P/1">\n'
            '<uml:Model xmi:id="model" name="%s">%s</uml:Model>%s</xmi:XMI>' % (name, content, after_model),
            encoding='utf-8')
        return str(path)
    return write


# --------------------------------------------------------------- model builders
def tags(**values):
    return TaggedValues(TaggedValue(k, v) for k, v in values.items())


def attr(name, attr_type='String', lower=1, upper=1, **kwargs):
    tagged = kwargs.pop('tags', None)
    stereotypes = kwargs.pop('stereotypes', None)
    return Attribute(id=name, name=name, attr_type=attr_type, lower=lower, upper=upper,
                     tagged_values=tags(**(tagged or {})),
                     stereotypes=Stereotypes(Stereotype(name=s) for s in (stereotypes or [])), **kwargs)


def cls(name, *attributes, **kwargs):
    tagged = kwargs.pop('tags', None)
    stereotypes = kwargs.pop('stereotypes', None)
    return Classe(name, name, attributes=Attributes(attributes), tagged_values=tags(**(tagged or {})),
                  stereotypes=Stereotypes(Stereotype(name=s) for s in (stereotypes or [])), **kwargs)


def end(class_name, name='', lower=1, upper=1, **kwargs):
    return AssociationEnd(class_name, name=name, id='%s-%s' % (class_name, name), lower=lower, upper=upper, **kwargs)


def assoc(id, source, target, **kwargs):
    return Association(id, source, target, **kwargs)


def project(classes, associations=(), generalizations=(), enumerations=(), name='Test'):
    return Project(name, list(classes), associations=list(associations), generalizations=list(generalizations),
                   enumerations=list(enumerations))


__all__ = ['Enumeration', 'EnumerationLiteral', 'Generalization', 'MANY', 'assoc', 'attr', 'cls', 'end', 'project',
           'tags']
