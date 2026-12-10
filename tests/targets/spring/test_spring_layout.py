# -*- coding: utf-8 -*-
"""The files of a generated Spring Boot project."""

import os
import re

from support import LIBRARY_XMI, OPERATIONS_MD, all_files, generate


def test_spring_layout(tmp_path):
    generator = generate(LIBRARY_XMI, 'spring', tmp_path, options={'java_package': 'org.acme.library'})
    files = all_files(generator.destination)
    java = 'backend/src/main/java/org/acme/library/'
    for expected in ('Dockerfile', 'docker-compose.yml', 'README.md', '.github/workflows/ci.yml', 'backend/pom.xml',
                     'backend/mvnw', 'backend/.mvn/wrapper/maven-wrapper.properties',
                     java + 'Application.java', java + 'domain/Book.java', java + 'domain/Person.java',
                     java + 'domain/CopyStatus.java', java + 'repository/BookRepository.java',
                     java + 'dto/BookDto.java', java + 'web/BookController.java',
                     java + 'security/Permissions.java', java + 'config/SecurityConfig.java',
                     'backend/src/main/resources/db/migration/h2/V1__initial_schema.sql',
                     'backend/src/main/resources/db/migration/postgresql/V1__initial_schema.sql',
                     'backend/src/test/java/org/acme/library/SecurityTests.java', 'frontend/src/App.tsx'):
        assert expected in files, expected
    # Abstract classes get no repository/controller; no placeholder is left.
    assert java + 'web/PersonController.java' not in files
    assert not [f for f in files if '+' in f]
    assert os.access(os.path.join(generator.destination, 'backend', 'mvnw'), os.X_OK)
    book = open(os.path.join(generator.destination, java, 'domain', 'Book.java')).read()
    assert book.startswith('package org.acme.library.domain;')


def test_spring_bean_names_do_not_clash(tmp_path, write_xmi):
    """Classes named like the generated application's own controllers (User -> UserController...)."""
    model = write_xmi(''.join('<packagedElement xmi:type="uml:Class" xmi:id="%s" name="%s">'
                              '<ownedAttribute xmi:id="%s_name" name="name" type="String"/></packagedElement>'
                              % (name, name, name) for name in ('User', 'Auth', 'Health', 'AuditLog')),
                      name='Clashes')
    generator = generate(model, 'spring', tmp_path / 'out', frontend='none')
    beans = []
    for path in all_files(generator.destination):
        if path.endswith('.java') and '/main/' in path:
            text = open(os.path.join(generator.destination, path)).read()
            match = re.search(r'^@(?:RestController|Component|Service|Configuration)(?:\("([^"]+)"\))?', text, re.M)
            if match:
                name = os.path.basename(path)[:-5]
                beans.append(match.group(1) or name[:1].lower() + name[1:])
            elif re.search(r'interface \w+ extends JpaRepository', text):
                name = os.path.basename(path)[:-5]
                beans.append(name[:1].lower() + name[1:])
    assert 'userController' in beans and 'security.userController' in beans
    assert len(beans) == len(set(beans)), sorted(beans)


def _plain_operations_model(tmp_path):
    plain = open(OPERATIONS_MD, encoding='utf-8').read()
    for line in plain.splitlines():
        if line.startswith('        +') and '(' in line:
            plain = plain.replace(line + '\n', '')
    stripped = tmp_path / 'plain.md'
    stripped.write_text(plain, encoding='utf-8')
    return str(stripped)


def test_spring_operations_are_not_implemented_methods(tmp_path, caplog):
    generator = generate(OPERATIONS_MD, 'spring', tmp_path, frontend='none')
    loan = open(os.path.join(generator.destination, 'backend', 'src', 'main', 'java', 'com', 'example', 'operations',
                             'domain', 'Loan.java'), encoding='utf-8').read()
    assert 'import java.util.List;' in loan and 'import java.time.LocalDate;' in loan
    assert ('    public Double lateFee(Integer days) {\n        throw new UnsupportedOperationException('
            '"Loan.lateFee is not implemented yet");\n    }\n') in loan
    assert 'public Boolean renew(Member who, Status state, LocalDate until, List<String> notes) {' in loan
    assert 'public static String nextCode() {' in loan and 'public void validate() {' in loan
    assert 'public void describe(Object item, Object amount) {' in loan
    assert loan.count(' price(') == 1 and loan.count('public String toString()') == 1
    assert 'save(' not in loan and 'getName' not in loan
    assert 'Operation "Loan.toString" is not generated' in caplog.text


def test_spring_operations_do_not_change_the_api_or_the_database(tmp_path):
    with_methods = generate(OPERATIONS_MD, 'spring', tmp_path / 'with', frontend='none')
    without = generate(_plain_operations_model(tmp_path), 'spring', tmp_path / 'without', frontend='none')
    different = [f for f in all_files(with_methods.destination) if f not in ('.uml2fmw', 'README.md')
                 and open(os.path.join(with_methods.destination, f), 'rb').read() !=
                 open(os.path.join(without.destination, f), 'rb').read()]
    assert sorted(different) == sorted(f for f in different if f.endswith(('Loan.java', 'Member.java'))), different
    assert len(different) == 2
