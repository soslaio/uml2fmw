# -*- coding: utf-8 -*-
"""Operations read from XMI, Visual Paradigm and Mermaid models."""

import pytest

from uml2fmw.models import MANY
from uml2fmw.readers import load_project

XMI = '''<?xml version="1.0" encoding="UTF-8"?>
<uml:Model xmlns:xmi="http://www.omg.org/spec/XMI/20131001" xmlns:uml="http://www.eclipse.org/uml2/5.0.0/UML"
           xmi:id="m" name="Shop">
  <packagedElement xmi:type="uml:Enumeration" xmi:id="status" name="LoanStatus">
    <ownedLiteral xmi:id="l1" name="OPEN"/>
  </packagedElement>
  <packagedElement xmi:type="uml:Class" xmi:id="member" name="Member"/>
  <packagedElement xmi:type="uml:Class" xmi:id="loan" name="Loan">
    <ownedAttribute xmi:id="loan_title" name="title" type="String"/>
    <ownedOperation xmi:id="op_fee" name="lateFee" visibility="protected">
      <ownedComment xmi:id="c1"><body>Fee for the days a loan is late.</body></ownedComment>
      <ownedParameter xmi:id="p1" name="days" type="Integer" direction="in"/>
      <ownedParameter xmi:id="p2" name="result" type="Real" direction="return"/>
    </ownedOperation>
    <ownedOperation xmi:id="op_renew" name="renew">
      <ownedParameter xmi:id="p3" name="who" type="member"/>
      <ownedParameter xmi:id="p4" name="status" type="status"/>
      <ownedParameter xmi:id="p5" name="tags" type="String">
        <lowerValue xmi:type="uml:LiteralInteger" xmi:id="p5l" value="0"/>
        <upperValue xmi:type="uml:LiteralUnlimitedNatural" xmi:id="p5u" value="*"/>
      </ownedParameter>
      <ownedParameter xmi:id="p6" type="Boolean"/>
    </ownedOperation>
    <ownedOperation xmi:id="op_code" name="nextCode" isStatic="true"/>
    <ownedOperation xmi:id="op_validate" name="validate" isAbstract="true"/>
    <ownedOperation xmi:id="op_unnamed"/>
  </packagedElement>
</uml:Model>
'''


@pytest.fixture(scope='module')
def loan(tmp_path_factory):
    path = tmp_path_factory.mktemp('xmi') / 'shop.xmi'
    path.write_text(XMI)
    return load_project(str(path)).classes['loan']


def test_xmi_operations_in_declaration_order_skipping_unnamed(loan):
    assert [o.name for o in loan.operations] == ['lateFee', 'renew', 'nextCode', 'validate']
    assert 'title' in loan.attributes and 'lateFee' not in loan.attributes


def test_xmi_operation_with_parameter_and_return_type(loan):
    fee = loan.operations.find('name', 'lateFee')
    assert fee.signature == 'lateFee(days: Integer): Real'
    assert fee.visibility == 'protected' and not fee.is_static and not fee.is_abstract
    assert fee.documentation == 'Fee for the days a loan is late.'
    assert fee.return_type.direction == 'return' and fee.parameters[0].direction == 'in'


def test_xmi_parameter_types_multiplicity_and_names(loan):
    renew = loan.operations.find('name', 'renew')
    who, status, tags, unnamed = list(renew.parameters)
    assert (who.type_kind, who.type_id) == ('class', 'member')
    assert (status.type_kind, status.type_id) == ('enumeration', 'status')
    assert tags.is_many and tags.upper is MANY and tags.lower == 0
    assert unnamed.name == 'arg4' and unnamed.attr_type == 'Boolean'
    assert renew.return_type is None


def test_xmi_static_and_abstract_operations(loan):
    assert loan.operations.find('name', 'nextCode').is_static
    assert loan.operations.find('name', 'validate').is_abstract
    assert not loan.operations.find('name', 'validate').is_static


def test_the_library_example_has_operations():
    from support import LIBRARY_XMI
    operations = dict((c.name, [o.signature for o in c.operations]) for c in load_project(LIBRARY_XMI).classes)
    assert operations['Loan'] == ['lateFee(days: Integer): Real']
    assert operations['Book'] == ['nextCode(): String', 'getTitle()']


VP = '''<?xml version="1.0" encoding="UTF-8"?>
<Project Author="a" Name="Loja" UmlVersion="2.x" Xml_structure="simple">
  <Models>
    <Class Abstract="false" Id="c_cliente" Name="Cliente" Visibility="public">
      <ModelChildren>
        <Attribute Id="a_nome" Name="nome" Type="String" Visibility="private"/>
      </ModelChildren>
    </Class>
    <Class Abstract="false" Id="c_pedido" Name="Pedido" Visibility="public">
      <ModelChildren>
        <Attribute Id="a_total" Name="total" Type="Numeric(10, 2)" Visibility="private"/>
        <Operation Abstract="false" Documentation_plain="Fee for late payment." Id="o_multa" Name="multa"
                   ReturnType="float" Scope="instance" Visibility="public">
          <ModelChildren>
            <Parameter Id="p1" Name="dias" Type="int"/>
            <Parameter Id="p2" Name="dono" Type="Cliente"/>
            <Parameter Id="p3" Name="itens" Type="String" Multiplicity="0..*"/>
          </ModelChildren>
        </Operation>
        <Operation Abstract="true" Id="o_validar" Name="validar" ReturnType="void" Scope="classifier">
          <ReturnType/>
          <ModelChildren>
            <Parameter Id="p4" Name="outro">
              <Type><DataType Idref="c_pedido" Name="Pedido"/></Type>
            </Parameter>
          </ModelChildren>
        </Operation>
        <Operation Id="o_codigo" Name="codigo">
          <ReturnType><DataType Name="String"/></ReturnType>
        </Operation>
        <Operation Idref="o_multa"/>
      </ModelChildren>
    </Class>
  </Models>
</Project>
'''


@pytest.fixture(scope='module')
def pedido(tmp_path_factory):
    path = tmp_path_factory.mktemp('vp') / 'loja.xml'
    path.write_text(VP)
    project = load_project(str(path))
    assert not project.classes['c_cliente'].operations
    return project.classes['c_pedido']


def test_visual_paradigm_operations_skip_references(pedido):
    assert [o.name for o in pedido.operations] == ['multa', 'validar', 'codigo']
    assert list(pedido.attributes.keys()) == ['total']


def test_visual_paradigm_operation_signature_and_classifiers(pedido):
    fee = pedido.operations.find('name', 'multa')
    assert fee.signature == 'multa(dias: int, dono: Cliente, itens: String[*]): float'
    assert fee.documentation == 'Fee for late payment.'
    assert not fee.is_static and not fee.is_abstract
    check = pedido.operations.find('name', 'validar')
    assert check.is_static and check.is_abstract and check.return_type is None  # 'void' is no return type


def test_visual_paradigm_return_type_as_element(pedido):
    assert pedido.operations.find('name', 'codigo').return_type.attr_type == 'String'


def test_visual_paradigm_class_types_are_resolved(pedido):
    owner = pedido.operations.find('name', 'multa').parameters[1]
    assert (owner.type_kind, owner.type_id) == ('class', 'c_cliente')
    other = pedido.operations.find('name', 'validar').parameters[0]
    assert (other.type_kind, other.type_id) == ('class', 'c_pedido')
    assert pedido.operations.find('name', 'multa').parameters[0].type_kind == 'primitive'


# ------------------------------------------------------------------- Mermaid
def mermaid_diagram(body):
    return '```mermaid\nclassDiagram\n%s\n```\n' % body


def read_mermaid(body):
    from uml2fmw.readers import mermaid
    return mermaid.read(mermaid_diagram(body))


def test_mermaid_method_with_parameters_and_return_type():
    loan = read_mermaid('class Loan {\n  +String title\n  +lateFee(Integer days) Real\n}').classes['Loan']
    fee = loan.operations.find('name', 'lateFee')
    assert fee.signature == 'lateFee(days: Integer): Real' and fee.visibility == 'public'
    assert list(loan.attributes.keys()) == ['title']


def test_mermaid_static_and_abstract_classifiers_in_both_positions():
    operations = read_mermaid('''class A {
        +nextCode()$ String
        +otherCode() String$
        +validate()*
        +check() bool*
        -secret()
    }''').classes['A'].operations
    assert [(o.name, o.is_static, o.is_abstract) for o in operations] == [
        ('nextCode', True, False), ('otherCode', True, False), ('validate', False, True), ('check', False, True),
        ('secret', False, False)]
    assert operations.find('name', 'nextCode').return_type.attr_type == 'String'
    assert operations.find('name', 'validate').return_type is None
    assert operations.find('name', 'secret').visibility == 'private'


def test_mermaid_parameter_without_a_type_and_many_valued_parameters():
    deposit = read_mermaid('class A {\n  +deposit(amount) bool\n}').classes['A'].operations[0]
    assert deposit.parameters[0].name == 'amount' and deposit.parameters[0].attr_type is None
    add = read_mermaid('class A {\n  +add(String tags [*], Integer sizes[0..*]) bool\n}').classes['A'].operations[0]
    assert [p.is_many for p in add.parameters] == [True, True]
    assert add.return_type.attr_type == 'bool'


def test_mermaid_parameter_types_name_classes_and_enumerations():
    loan = read_mermaid('''class Member
    class Loan {
        +renew(Member who, Status status) Member
    }
    class Status {
        <<enumeration>>
        OPEN
    }''').classes['Loan']
    who, status = loan.operations[0].parameters
    assert (who.type_kind, who.type_id) == ('class', 'Member')
    assert (status.type_kind, status.type_id) == ('enumeration', 'Status')
    assert (loan.operations[0].return_type.type_kind) == 'class'


def test_mermaid_method_declared_outside_the_class_body():
    book = read_mermaid('class Book\nBook : +String title\nBook : +isAvailable() Boolean').classes['Book']
    assert book.operations[0].signature == 'isAvailable(): Boolean' and list(book.attributes.keys()) == ['title']


def test_mermaid_types_with_arguments_are_still_rejected():
    from uml2fmw.readers import MermaidError
    with pytest.raises(MermaidError, match='max_length'):
        read_mermaid('class A {\n  +String(50) title\n}')
    with pytest.raises(MermaidError, match='max_digits'):
        read_mermaid('class A {\n  +Numeric(10, 2) price\n}')
    # Empty parentheses are a method with no parameters, not a type with arguments.
    assert read_mermaid('class A {\n  +deposit() bool\n}').classes['A'].operations[0].signature == 'deposit(): bool'


def test_mermaid_examples_of_the_usage_guide_are_read():
    import os
    import re
    from support import ROOT
    from uml2fmw.readers import mermaid
    guide = open(os.path.join(ROOT, 'docs', 'usage.md'), encoding='utf-8').read()
    diagrams = re.findall(r'^ *```mermaid\n(.*?)^ *```$', guide, re.S | re.M)
    assert len(diagrams) >= 2
    for body in diagrams:
        mermaid.read('```mermaid\n%s```\n' % body)
    loan = mermaid.read('```mermaid\n%s```\n' % diagrams[-1]).classes['Loan']
    assert [o.name for o in loan.operations] == ['lateFee', 'renew', 'nextCode', 'validate']


def test_mermaid_collections_are_many_valued_members(tmp_path):
    model = tmp_path / 'm.md'
    model.write_text('''```mermaid
classDiagram
    class Palavra {
        +String texto
        +List~String~ tags
    }
    class Dicionario {
        +listarPalavras() List~Palavra~
        +adicionar(List~Palavra~ palavras, Set~String~ origens) Boolean
        +nomes() Collection~String~$
    }
```
''', encoding='utf-8')
    project = load_project(str(model))
    palavra = project.classes.find('name', 'Palavra')
    assert palavra.attributes.find('name', 'tags').multiplicity == '0..*'
    operations = dict((o.name, o) for o in project.classes.find('name', 'Dicionario').operations)
    assert operations['listarPalavras'].signature == 'listarPalavras(): Palavra[*]'
    assert operations['adicionar'].signature == 'adicionar(palavras: Palavra[*], origens: String[*]): Boolean'
    assert operations['nomes'].is_static and operations['nomes'].return_type.multiplicity == '0..*'
