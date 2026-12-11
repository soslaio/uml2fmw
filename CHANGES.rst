Changes
=======

All notable changes to uml2fmw. The format follows `Keep a Changelog <https://keepachangelog.com/en/1.1.0/>`_ and
the versions follow `Semantic Versioning <https://semver.org/>`_ (before 1.0, a breaking change raises the minor
version).

New entries go under *Unreleased*, grouped by Added, Changed, Deprecated, Removed, Fixed and Security, and written
for users. ``python tools/release.py X.Y.Z`` prepares a release: it renames *Unreleased* to
``X.Y.Z (YYYY-MM-DD)``, commits it and creates the tag ``vX.Y.Z``, and pushing that tag publishes it
(see ``docs/releasing.md``).

Unreleased
----------

0.9.0 (2026-12-10)
------------------

Added
~~~~~
- The name of the generated project (its folder, package and derived names) can be chosen: ``--name`` on the command
  line, or ``package`` in the model (the ``yaml uml2fmw`` block of a Markdown model, the ``package`` tagged value of
  an XMI or Visual Paradigm model). In a terminal, uml2fmw also shows the name it derived from the model and lets you
  accept it or type another; scripts, CI and ``-q`` are never asked. Invalid names (characters, more than 30
  characters, keywords, names the application uses) are rejected with the reason.
- The operations (methods) of a UML class become methods of the generated model class in Django, FastAPI and Spring
  Boot, with typed parameters and return values, ``static`` support and the documentation as docstring/Javadoc. Each
  method only raises ``NotImplementedError`` (Python) or ``UnsupportedOperationException`` (Java) saying that it is not
  implemented yet, so you write the body. Operations that would replace something the application needs (``save``,
  ``toString``, a field name, an overload...) are skipped with a warning, and getters/setters of attributes are
  skipped silently. Generating again replaces the folder and the code you wrote in the methods: see
  ``docs/mapping.md#operations``.
- Mermaid diagrams accept methods (``+lateFee(Integer days) Real``, ``$`` for static, ``*`` for abstract).
- Mermaid collections such as ``List~Word~``, ``Set~Word~`` or ``Collection~Word~`` are read as a many-valued type in
  attributes, parameters and return values (``+listWords() List~Word~``). Other generics are still rejected.

Changed
~~~~~~~
- The name of the generated project derived from the model name is now at most 30 characters: words that say nothing
  (``de``, ``of``, ``diagram``, ``uml``...) and then the last words are dropped (``Sistema de Anotação de Vocabulário
  de Inglês Diagrama UML`` gives ``sistema_anotacao_vocabulario``). This also keeps the Django table names under the
  PostgreSQL limit. A model with a longer name is generated in a new folder: use ``--name`` or ``package`` to keep the
  old one.
- Operations in XMI and Visual Paradigm models, which used to be ignored, now generate methods.
- A method in a Mermaid class no longer makes reading the model fail. Generics in a method (``~T~``) are still
  rejected, with the line.
- Django projects now include their initial migration (``<package>/migrations/0001_initial.py``). The application
  starts with ``python manage.py migrate`` or ``docker compose up`` without running ``makemigrations`` first, which
  used to leave the database without the tables of the model (every page failed with a database error). Create the
  migrations of later changes to the models with ``makemigrations``; generating the project again still replaces the
  whole folder, migrations included.
- FastAPI projects now include their initial Alembic revision (``backend/migrations/versions/0001_initial.py``). The
  application starts with ``alembic upgrade head`` or ``docker compose up`` without running
  ``alembic revision --autogenerate`` first, which used to start the container without any table (the tables of the
  model, sign-in and auditing). The revision matches the models (``alembic check`` finds nothing to migrate); create
  the revisions of later changes with ``alembic revision --autogenerate``. Generating the project again still
  replaces the whole folder, migrations included.

Fixed
~~~~~
- Mermaid attributes and parameters written in UML notation (``-nome: String``, ``cadastrar(termo: String)``, and a
  return type after a colon) were read with the name and the type swapped, so the generated forms had fields called
  ``String`` or ``Long``. They are now read like ``String nome``.
- Django models that inherit from an abstract class no longer take the ``verbose_name`` of the parent (the admin and
  the messages called a subclass by its parent's name), and a subclass with a ``verbose_name`` of its own keeps the
  ``ordering`` of its abstract parent, as it already did in the FastAPI, Spring Boot and React applications.
  Generating a project again changes the names and the order of those models.
- The ``makemigrations --check`` step of the CI workflow of a new Django project no longer fails because the
  migrations were missing.

0.8.0 (2026-12-10)
------------------

Added
~~~~~
- ``tools/release.py X.Y.Z`` prepares a release: it checks the repository and the changelog, dates the *Unreleased*
  section, commits ``CHANGES.rst`` and creates the annotated tag, and prints the ``git push`` command to publish it
  without pushing anything. ``--dry-run`` shows the plan first. Pre-releases are still prepared by hand
  (``docs/releasing.md``).

Changed
~~~~~~~
- **Breaking:** the default framework is now ``django``. ``uml2fmw MODEL`` without ``--framework`` generates a Django
  application, where it used to generate a Pyramid one. Since generating again replaces the application folder,
  regenerating an old Pyramid project without ``--framework`` replaces it with a Django project.

Removed
~~~~~~~
- **Breaking:** the Pyramid framework. ``--framework pyramid`` is no longer accepted, the ``pyramid`` extra of the
  package is gone and so is the ``uml2pyramid.py`` script. Models written in the SQLAlchemy/colander style
  (``nullable``, ``title``, ``description`` tagged values...) are still read and generate the same Django, FastAPI
  and Spring Boot applications. To keep generating Pyramid applications, stay on the previous release.

0.7.0 (2026-12-10)
------------------

Added
~~~~~
- Markdown files with Mermaid class diagrams are accepted as models (``uml2fmw README.md``): classes, attributes,
  enumerations, inheritance, composition, aggregation and associations with multiplicities and role labels are read
  from the ``classDiagram``, and the information Mermaid cannot express (tagged values, roles and permissions,
  primary keys, defaults, the name of the other end of an association, documentation) goes in an optional
  ``yaml uml2fmw`` block after the diagram. Methods, generics, namespaces and other syntax that would change the
  model are reported with their line instead of being ignored. A file with several class diagrams needs
  ``--diagram`` (position or title). See ``docs/usage.md`` and ``examples/library.md``.
- Release workflow (``.github/workflows/release.yml``): pushing a ``vX.Y.Z`` tag builds the package, checks it,
  publishes it to PyPI through Trusted Publishing and creates the GitHub release with the notes from this file.

Changed
~~~~~~~
- Internal reorganization (the generated applications are identical): each framework and the React frontend is a
  self-contained folder, ``uml2fmw/targets/<name>/``, with its template context code (``context.py``), its
  scaffold (``scaffold/``) and its declaration (``__init__.py``: frontends and command line options). The
  framework-independent modules (schema, security, API contract and the Python source helpers) moved from
  ``uml2fmw.frameworks`` to ``uml2fmw.mapping``, and no target imports another one. ``uml2fmw.frameworks`` and
  ``uml2fmw/scaffolds`` no longer exist, ``uml2fmw/config.yml`` only keeps the default framework, the template
  engines and the package placeholder, and the Spring Boot scaffold folder ``spring_boot`` is now ``targets/spring``.
  The tests mirror the layout: ``tests/core`` and ``tests/targets/<name>``.
- **Breaking:** an option of a framework other than the one being generated is now an error (exit code 2) instead
  of being silently ignored: ``uml2fmw model.uml --framework django --java-package org.acme`` fails because
  ``--java-package`` only applies to ``spring``. ``Generator(options=...)`` applies the same rule. Each framework
  declares its own options, and ``uml2fmw --help`` lists them in a group named after the framework.
- Pyramid: the generated applications require ``pyramid>=2.0,<3`` (there was no upper bound), and the ``pyramid``
  extra uses the same range. The scaffold folder is now ``uml2fmw/scaffolds/pyramid`` (it was ``pyramid_1_7``, after
  the Pyramid 1.7 scaffold it started from); the home page and the ``.ini`` files point to the Pyramid 2
  documentation instead of 1.7.
- The package is published as ``uml2fmw`` (it was named ``py2fmw``, unlike the command, the import package and the
  repository). If ``py2fmw`` is installed, uninstall it before installing ``uml2fmw``.
- Packaging moved from ``setup.py`` to ``pyproject.toml``; the version now comes from the git tag (setuptools-scm),
  so it is no longer written in the code. The extras (``testing``, ``pyramid``, ``postgres``) are unchanged.
- The ``LICENSE`` file now holds the GNU GPL v3 text, the license the package has always declared (it held the MIT
  text by mistake). The package metadata uses the SPDX expression ``GPL-3.0-only``.

0.6.0 (2026-12-10)
------------------
- **Breaking:** the generator now requires Python 3.12 or newer (it was 3.8). It is tested on 3.12, 3.13, 3.14 and
  3.15; pip refuses to install it on older interpreters. The generated applications are not affected.
- Minimum versions for the required dependencies: chameleon 4.6, Jinja2 3.1, lxml 5.0 and PyYAML 6.0.2.
- The ``testing`` extra installs Django 4.2 to 5.x, the same range the Django scaffold generates; the ``postgres``
  extra installs ``pgserver`` only on Python 3.12 (it has no wheels for newer versions).
- Tests: the PostgreSQL tests use the server in ``UML2FMW_TEST_POSTGRES_URL`` (PostgreSQL 13 or newer) on any
  Python version, and fall back to ``pgserver`` when it is installed. The embedded server no longer fails on macOS
  because of the Unix socket path length.
- Continuous integration for the generator (``.github/workflows/tests.yml``): flake8 and the unit tests on every
  supported Python version, and the full suite, with PostgreSQL, on 3.12.

0.5.0 (2026-12-08)
------------------
- Security in every generated application: sign-in, role-based access control,
  user management by administrators, audit log of changes and sign-ins.

  - Roles and permissions come from the UML model: tagged values ``roles``
    (model) and ``view_roles``/``create_roles``/``update_roles``/
    ``delete_roles`` (model or classes). Default roles: admin, editor, viewer.
  - Django: pages require sign-in and the permission of each action (a group
    per role, kept in sync after ``migrate``), django-axes lockout, Argon2,
    Content-Security-Policy, HSTS, ``ensure_admin`` command, ``audit`` app.
  - FastAPI: server-side sessions in secure cookies, CSRF tokens, Argon2,
    lockout, ``/api/auth``, ``/api/users``, ``/api/roles``, ``/api/audit``,
    security headers, ``python -m app.manage create-admin/ensure-admin``.
  - React: sign-in page, redirection when the session ends, actions hidden
    without permission, users and audit log pages, strict CSP.
  - Pyramid: Pyramid 2 security policy, sign-in page, CSRF, lockout, user
    management command (``<package>_users``), tests.
- Spring Boot target (``--framework spring``): Spring Boot 4 / Java 21 REST
  API with JPA entities, records, Flyway migrations (H2 and PostgreSQL),
  Spring Security and tests; the same API contract as FastAPI, so the same
  React frontend (``--frontend react|none``). ``--java-package`` option.
- GitHub Actions workflow in every generated application: tests, migration
  checks, ``check --deploy`` (Django), pip-audit, npm audit, OWASP
  dependency-check (Spring Boot).
- Production settings: Django requires ``DJANGO_SECRET_KEY`` when debug is off;
  FastAPI/Spring Boot have ``APP_ENV=production`` (secure cookies, HSTS, no API
  docs, database required). Docker images create the first administrator.
- Names of the generated applications' own tables, classes and API paths
  (users, sessions, audit log...) are never used by model classes.
- FastAPI: Alembic migrations create circular foreign keys after their
  tables (they failed on PostgreSQL).
- Model tagged values are also read from the package holding the model
  (Enterprise Architect).
- Examples with custom roles (clinic, HR, warehouse); the tests also run the
  generated applications on PostgreSQL (pgserver) and the React interface
  against both APIs.

0.4.0
-----
- FastAPI support (``--framework fastapi``): SQLAlchemy 2.0 models, Pydantic v2
  schemas, CRUD routers, Alembic migrations and API tests.
- React + TypeScript frontend for frameworks without a template system
  (``--frontend react``, the default for FastAPI; ``--frontend none`` for an API
  only).
- The mapping decisions (types, keys, relationships, names) are shared by every
  framework (``uml2fmw/frameworks/schema.py``).
- Deployment: Dockerfile and docker-compose.yml (PostgreSQL) for Django and
  FastAPI; Django reads ``DATABASE_URL``, serves static files with WhiteNoise and
  runs with Gunicorn.
- Jinja2 templates (``*.j2``) besides Chameleon (``*.u2p``); templates can be
  rendered once per model (``+model+`` file names).
- Django: URLs use the type of the primary key (a malformed UUID now gives 404).
- Pyramid: primary keys marked as ID, file types, and form schemas built after
  all mappers are configured (reference cycles between classes work).
- Twelve new example models (``examples/``) with class diagrams, built by
  ``tools/build_examples.py``; every example is generated and run by the tests.
- Documentation: usage, mapping, per-framework guides and deployment guide.

0.3.0
-----
- Django support: ``uml2fmw MODEL --framework django`` generates a Django 4.2+
  project (models, admin, forms, CRUD views, URLs, templates and tests).
- Standard XMI 2.x (UML 2.x) models can be read, besides Visual Paradigm XML.
  The format is detected automatically.
- Ported to Python 3 (3.8+). The unpublished ``gentle`` dependency was replaced
  by ``uml2fmw.containers``/``uml2fmw.utils``; ``docopt`` was replaced by
  ``argparse``; ``distutils`` is no longer used.
- New ``uml2fmw`` command (also ``python -m uml2fmw``) with ``--framework``,
  ``--output`` and ``--force`` options. ``uml2pyramid.py`` still works.
- The generator no longer depends on the current directory, and only replaces
  output folders it created itself.
- Pyramid scaffold: foreign key columns for to-one associations, the
  ``ForeignKey`` tagged value, primary key for classes without one, UML types
  translated to SQLAlchemy types, classes ordered by references (needed by
  colanderalchemy), project names that aren't valid package names, and the
  logger ``qualname`` of development.ini.
- Test suite (pytest) and example model (``examples/library.uml``).

0.2
---
- Classes de dados para Estados e Cidades do Brasil.

0.1
---

- Versão inicial, com métodos úteis.
