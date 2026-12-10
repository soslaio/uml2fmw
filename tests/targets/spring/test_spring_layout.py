# -*- coding: utf-8 -*-
"""The files of a generated Spring Boot project."""

import os
import re

from support import LIBRARY_XMI, all_files, generate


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
