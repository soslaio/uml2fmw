# -*- coding: utf-8 -*-
import pytest
from lxml import etree

from conftest import EA_XMI, LIBRARY_XMI, VP_XML, XMI1
from uml2fmw.models import MANY, Project
from uml2fmw.readers import UnsupportedFormatError, UnsupportedXmiError, load_project


# ------------------------------------------------------------------ detection
def test_format_detection(tmp_path):
    assert load_project(LIBRARY_XMI).source_format == 'XMI 2.x'
    assert load_project(VP_XML).source_format == 'Visual Paradigm XML'
    with pytest.raises(UnsupportedXmiError, match='UML 1.x'):
        load_project(XMI1)
    other = tmp_path / 'other.xml'
    other.write_text('<catalog><book/></catalog>')
    with pytest.raises(UnsupportedFormatError):
        load_project(str(other))


def test_external_entities_are_not_resolved(tmp_path):
    secret = tmp_path / 'secret.txt'
    secret.write_text('TOP-SECRET')
    model = tmp_path / 'model.xmi'
    model.write_text('<?xml version="1.0"?><!DOCTYPE x [<!ENTITY s SYSTEM "file://%s">]>'
                     '<uml:Model xmlns:xmi="http://www.omg.org/spec/XMI/20131001" '
                     'xmlns:uml="http://www.eclipse.org/uml2/5.0.0/UML" xmi:id="m" name="M">'
                     '<packagedElement xmi:type="uml:Class" xmi:id="c" name="C">'
                     '<ownedComment xmi:id="k"><body>&s;</body></ownedComment></packagedElement>'
                     '</uml:Model>' % secret)
    assert 'TOP-SECRET' not in load_project(str(model)).classes['c'].documentation


def test_project_from_xml_is_kept_for_compatibility():
    assert Project.from_xml(VP_XML).name == 'Loja'


# ----------------------------------------------------------------- XMI: Papyrus
@pytest.fixture(scope='module')
def library():
    return load_project(LIBRARY_XMI)


def test_xmi_project_and_classes(library):
    assert library.name == 'Library' and library.package == 'library'
    assert library.documentation == 'Catalogue and loans of a small library.'
    names = [c.name for c in library.classes]
    assert sorted(names) == ['Author', 'Book', 'Copy', 'Loan', 'Member', 'Person', 'Publisher']
    # DataTypes, enumerations and primitive types are not classes.
    assert 'Address' not in names and 'CopyStatus' not in names
    # Parents come before their children.
    assert names.index('Person') < names.index('Author') and names.index('Person') < names.index('Member')


def test_xmi_class_details(library):
    person = library.classes['_Person']
    assert person.is_abstract
    assert [c.name for c in person.children] == ['Author', 'Member']
    assert [p.name for p in library.classes['_Author'].parents] == ['Person']
    assert library.classes['_Author'].documentation == 'Someone who wrote at least one book.'
    assert library.classes['_Book'].documentation.startswith('A title of the catalogue')


def test_xmi_attribute_types_and_multiplicities(library):
    book = library.classes['_Book'].attributes
    assert book['title'].attr_type == 'String' and book['title'].type_kind == 'primitive'
    assert (book['title'].lower, book['title'].upper) == (1, 1)
    # Eclipse UML2 omits value="0" in <lowerValue>.
    assert (book['pages'].lower, book['pages'].upper) == (0, 1)
    assert (book['keywords'].lower, book['keywords'].upper) == (0, MANY)
    assert book['price'].attr_type == 'Decimal'  # locally defined PrimitiveType
    assert book['isbn'].documentation == '13 digits, without dashes.'
    address = library.classes['_Publisher'].attributes['address']
    assert (address.attr_type, address.type_kind) == ('Address', 'datatype')
    status = library.classes['_Copy'].attributes['status']
    assert (status.attr_type, status.type_kind, status.type_id) == ('CopyStatus', 'enumeration', '_CopyStatus')


def test_xmi_default_values(library):
    assert library.classes['_Member'].attributes['active'].default == 'true'
    assert library.classes['_Book'].attributes['price'].default == '0.00'
    assert library.classes['_Copy'].attributes['status'].default_literal == 'available'


def test_xmi_stereotypes_and_tagged_values(library):
    book = library.classes['_Book']
    assert book.stereotypes.names == ['Model']
    assert book.tagged_values.value('ordering') == 'title'
    isbn = book.attributes['isbn']
    assert isbn.stereotypes.names == ['Field']
    assert [(tv.name, tv.value) for tv in isbn.tagged_values] == [
        ('max_length', '13'), ('unique', 'true'), ('verbose_name', 'ISBN')]


def test_xmi_enumerations(library):
    status = library.enumerations['_CopyStatus']
    assert [lit.name for lit in status.literals] == ['available', 'on loan', 'lost']


def test_xmi_associations(library):
    by_name = {a.name or a.target.name: a for a in library.associations}
    writes = by_name['writes']
    assert (writes.from_id, writes.to_id) == ('_Book', '_Author')
    assert (writes.target.name, writes.target.lower, writes.target.upper) == ('authors', 1, MANY)
    assert (writes.source.name, writes.source.upper) == ('books', MANY)

    copies = by_name['copies']
    assert copies.target.is_composite and copies.source.name == 'book'

    # Both ends owned by the association: navigability decides the direction.
    copy = by_name['copy']
    assert (copy.from_id, copy.to_id) == ('_Loan', '_Copy')
    assert copy.target.navigable and not copy.source.navigable

    # Attribute typed by a class without association -> implicit association.
    favorite = by_name['favoriteBook']
    assert favorite.implicit and (favorite.from_id, favorite.to_id) == ('_Member', '_Book')
    assert favorite.target.lower == 0


def test_xmi_association_attributes(library):
    book = library.classes['_Book']
    assert [a.name for a in book.association_attributes] == ['authors', 'publisher', 'copies', 'sequelOf']
    assert book.attributes['publisher'].to_id == '_Publisher'
    assert book.attributes['sequelOf'].to_id == '_Book'
    # Association ends are not plain attributes.
    assert 'authors' not in [a.name for a in book.attributes.plain_attributes]


# ------------------------------------------------------- XMI: other dialects
def test_enterprise_architect_dialect():
    project = load_project(EA_XMI)
    assert project.name == 'EA_Model'
    customer, order, product = (project.classes.by_name(n) for n in ('Customer', 'Order', 'Product'))
    assert customer.attributes['name'].attr_type == 'String'        # <type xmi:idref="EAJava_String"/>
    assert customer.attributes['vip'].attr_type == 'boolean'
    assert customer.attributes['counter'].is_static
    assert product.attributes['name'].attr_type == 'String'         # 'EAnone_String'
    # Tags and documentation from xmi:Extension.
    assert product.tagged_values.value('tablename') == 'shop_products'
    assert product.stereotypes.names == ['view_class'] and product.is_view_class
    assert product.documentation == 'Something we sell.'
    price = product.attributes['price']
    assert price.tagged_values.value('field_type') == 'DecimalField'
    assert price.tagged_values.value('max_digits') == '8'
    assert price.documentation == 'Unit price, taxes included.'
    # <memberEnd xmi:idref="..."/> children.
    assert [a.name for a in order.association_attributes] == ['customer', 'products']
    assert order.attributes['products'].upper is MANY


def test_model_root_without_xmi_wrapper_and_library_types(tmp_path):
    path = tmp_path / 'model.uml'
    path.write_text(
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<uml:Model xmi:version="20131001" xmlns:xmi="http://www.omg.org/spec/XMI/20131001" '
        'xmlns:uml="http://www.eclipse.org/uml2/5.0.0/UML" xmi:id="m" name="Root Only">'
        '<packagedElement xmi:type="uml:Package" xmi:id="p" name="pkg">'
        '<packagedElement xmi:type="uml:Class" xmi:id="c" name="Thing">'
        '<ownedAttribute xmi:id="a1" name="label"><type xmi:type="uml:PrimitiveType" '
        'href="pathmap://UML_LIBRARIES/EcorePrimitiveTypes.library.uml#EString"/></ownedAttribute>'
        '<ownedAttribute xmi:id="a2" name="size"><type href="http://www.omg.org/spec/UML/20131001/'
        'PrimitiveTypes.xmi#Integer"/></ownedAttribute>'
        '<ownedAttribute xmi:id="a3" name="md"><type href="UML_Standard_Profile.mdzip#eee_1045467100323">'
        '<xmi:Extension extender="MagicDraw UML 2021x"><referenceExtension '
        'referentPath="UML Standard Profile::UML2 Metamodel::PrimitiveTypes::Boolean" '
        'referentType="PrimitiveType"/></xmi:Extension></type></ownedAttribute>'
        '<ownedAttribute xmi:id="a4" name="legacy" lower="0" upper="-1" type="String"/>'
        '</packagedElement></packagedElement></uml:Model>')
    project = load_project(str(path))
    assert project.package == 'root_only'
    attributes = project.classes['c'].attributes
    assert attributes['label'].attr_type == 'String'
    assert attributes['size'].attr_type == 'Integer'
    assert attributes['md'].attr_type == 'Boolean'
    assert (attributes['legacy'].attr_type, attributes['legacy'].lower, attributes['legacy'].upper) == \
        ('String', 0, MANY)


def test_association_class_and_nary_association(write_xmi):
    path = write_xmi(
        '<packagedElement xmi:type="uml:Class" xmi:id="s" name="Student"/>'
        '<packagedElement xmi:type="uml:Class" xmi:id="c" name="Course"/>'
        '<packagedElement xmi:type="uml:Class" xmi:id="r" name="Room"/>'
        '<packagedElement xmi:type="uml:AssociationClass" xmi:id="e" name="Enrollment" memberEnd="e1 e2">'
        '<ownedAttribute xmi:id="grade" name="grade" type="s"/>'
        '<ownedEnd xmi:id="e1" name="student" type="s"><upperValue xmi:type="uml:LiteralUnlimitedNatural" '
        'xmi:id="u1" value="*"/></ownedEnd>'
        '<ownedEnd xmi:id="e2" name="course" type="c"><upperValue xmi:type="uml:LiteralUnlimitedNatural" '
        'xmi:id="u2" value="*"/></ownedEnd></packagedElement>'
        '<packagedElement xmi:type="uml:Association" xmi:id="n" name="ternary" memberEnd="n1 n2 n3">'
        '<ownedEnd xmi:id="n1" type="s"/><ownedEnd xmi:id="n2" type="c"/><ownedEnd xmi:id="n3" type="r"/>'
        '</packagedElement>')
    project = load_project(path)
    enrollment = project.classes['e']
    links = [(a.name, a.to_id, a.lower, a.upper) for a in enrollment.association_attributes]
    assert ('student', 's', 1, 1) in links and ('course', 'c', 1, 1) in links
    assert 'ternary' not in [a.name for a in project.associations]


def test_comments_attached_by_annotated_element(write_xmi):
    path = write_xmi(
        '<ownedComment xmi:id="k" annotatedElement="c"><body>Documented from the package.</body></ownedComment>'
        '<packagedElement xmi:type="uml:Class" xmi:id="c" name="C"/>')
    assert load_project(path).classes['c'].documentation == 'Documented from the package.'


def test_model_tagged_values(write_xmi):
    """Tags of a stereotype applied to the model, or of the single package holding it (Enterprise Architect)."""
    path = write_xmi('<packagedElement xmi:type="uml:Class" xmi:id="c" name="C"/>',
                     after_model='<P:Application xmi:id="s" base_Package="model" roles="clerk, manager"/>')
    assert load_project(path).tagged_values.value('roles') == 'clerk, manager'

    path = write_xmi(
        '<packagedElement xmi:type="uml:Package" xmi:id="pkg" name="Shop">'
        '<packagedElement xmi:type="uml:Class" xmi:id="c" name="C"/></packagedElement>',
        after_model='<xmi:Extension extender="Enterprise Architect"><elements>'
                    '<element xmi:idref="pkg" xmi:type="uml:Package"><tags>'
                    '<tag xmi:id="t1" name="roles" value="clerk" modelElement="pkg"/>'
                    '<tag xmi:id="t2" name="delete_roles" value="" modelElement="pkg"/>'
                    '</tags></element></elements></xmi:Extension>')
    project = load_project(path)
    assert project.tagged_values.value('roles') == 'clerk'
    assert project.tagged_values.value('delete_roles') == ''


# --------------------------------------------------------- Visual Paradigm XML
@pytest.fixture(scope='module')
def loja():
    return load_project(VP_XML)


def test_visual_paradigm_project(loja):
    assert (loja.name, loja.author, loja.package) == ('Loja', 'Rogério Pereira', 'loja')
    assert [c.name for c in loja.classes] == ['Cliente', 'PessoaFisica', 'Pedido']
    assert [c.name for c in loja.classes.view_classes] == ['Cliente', 'Pedido']


def test_visual_paradigm_classes_and_attributes(loja):
    cliente = loja.classes['c_cliente']
    assert cliente.tablename == 'clientes' and cliente.title == 'Clientes'
    assert [a.name for a in cliente.attributes] == ['id', 'nome', 'ativo']  # reference <Attribute Idref> skipped
    assert cliente.attributes['id'].tagged_values['primary_key'].value == 'True'
    assert cliente.attributes['id'].tagged_values['primary_key'].tagv_type == 'Boolean'
    nome = cliente.attributes['nome']
    assert nome.attr_type == 'String(100)'
    assert nome.tagged_values['widget'].value == 'TextInputWidget'  # value from <DataType Name=...>
    assert [tv.name for tv in nome.tagged_values.widget_related] == ['widget:size']
    assert [tv.name for tv in nome.colander_tagged_values] == ['title', 'description', 'widget']
    # Attribute stereotypes don't leak into the class.
    assert cliente.stereotypes.names == ['view_class']


def test_visual_paradigm_relationships(loja):
    cliente, pf, pedido = (loja.classes[i] for i in ('c_cliente', 'c_pf', 'c_pedido'))
    assert [p.name for p in pf.parents] == ['Cliente'] and [c.name for c in cliente.children] == ['PessoaFisica']
    assert cliente.polymorphic_on == 'tipo' and pf.polymorphic_identity == 'pessoafisica'
    assert len(loja.associations) == 1  # the reference without Id is ignored
    attribute = pedido.attributes['cliente']
    assert attribute.is_association_attribute and attribute.to_id == 'c_cliente'
    assert attribute.tagged_values.value('title') == 'Cliente'
    assert pedido.related_classes == ['c_cliente']


def test_class_order_follows_references():
    project = load_project(LIBRARY_XMI)
    names = [c.name for c in project.classes]
    # Member references Book (favoriteBook), Book references Publisher: referenced classes first.
    assert names.index('Publisher') < names.index('Book') < names.index('Member')


def test_xml_syntax_errors_are_reported(tmp_path):
    broken = tmp_path / 'broken.xmi'
    broken.write_text('<xmi:XMI')
    with pytest.raises(etree.XMLSyntaxError):
        load_project(str(broken))
