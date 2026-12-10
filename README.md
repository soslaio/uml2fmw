# uml2fmw

Generates the skeleton of web applications from UML class models: Python (Django, FastAPI, Pyramid) or Java
(Spring Boot), with a React user interface for the APIs.

| Framework | What is generated |
| --- | --- |
| **Django** (4.2+) | Project + app: models, admin, model forms, list/detail/create/update/delete pages, URLs, templates, tests, Dockerfile |
| **FastAPI + React** | REST API (FastAPI, SQLAlchemy 2, Pydantic 2, Alembic) with tests, and a React + TypeScript user interface; Dockerfile |
| **Spring Boot + React** (`spring`) | REST API in Java 21 (Spring Boot 4, JPA, Flyway, Maven wrapper) with tests, the same React user interface; Dockerfile |
| **FastAPI** / **Spring Boot** (`--frontend none`) | The REST API only |
| **Pyramid** 2 (legacy scaffold) | SQLAlchemy models with colander/deform forms for the `view_class` classes |

Every generated application has **sign-in and role-based access control**: the roles and what each one may view,
create, update and delete come from tagged values of the UML model ([docs/security.md](docs/security.md)). Users
are managed by administrators, passwords are hashed with Argon2 (bcrypt in Spring Boot), repeated failed sign-ins
lock the account, sessions use secure cookies with CSRF protection, responses carry a strict
Content-Security-Policy, and changes are recorded in an audit log. Each application also comes with a GitHub
Actions workflow (tests and dependency audits).

Model files: **XMI 2.x** (Eclipse Papyrus, Enterprise Architect, MagicDraw/Cameo, StarUML, Visual Paradigm...), the
**Visual Paradigm XML** export and **Markdown files with Mermaid class diagrams** (no UML tool needed; see
[examples/library.md](examples/library.md)). The format is detected automatically.

## Quick start

The generator requires Python 3.12+ (tested on 3.12 to 3.15). The generated applications have their own
requirements: Python 3.10+ for the Python ones, Java 21+ for Spring Boot, and Node.js 20.19+ for the React frontend.

```bash
pip install .
uml2fmw examples/library.uml --framework django      # -> generated/library/
uml2fmw examples/library.uml --framework fastapi     # -> generated/library/ (backend/ + frontend/)
uml2fmw examples/library.uml --framework spring      # -> generated/library/ (backend/ + frontend/)
```

Then follow the `README.md` of the generated application. For Django:

```bash
cd generated/library
pip install -r requirements.txt
python manage.py makemigrations library && python manage.py migrate
python manage.py createsuperuser                     # the first administrator
python manage.py runserver                           # http://127.0.0.1:8000/
```

For FastAPI + React:

```bash
cd generated/library/backend
pip install -r requirements-dev.txt
alembic revision --autogenerate -m "initial" && alembic upgrade head
python -m app.manage create-admin admin              # the first administrator
uvicorn app.main:app --reload                        # API: http://127.0.0.1:8000/docs
cd ../frontend && npm install && npm run dev         # UI:  http://localhost:5173/
```

For Spring Boot + React:

```bash
cd generated/library/backend
ADMIN_USERNAME=admin ADMIN_PASSWORD='a long unique password' ./mvnw spring-boot:run    # API on port 8000
cd ../frontend && npm install && npm run dev         # UI:  http://localhost:5173/
```

All of them can be deployed with `docker compose up --build` (application + PostgreSQL).

## Documentation

| Document | Contents |
| --- | --- |
| [docs/usage.md](docs/usage.md) | Installation, command line options, exporting models from UML tools, modelling tips, workflow |
| [docs/mapping.md](docs/mapping.md) | How classes, attributes, types, associations and tagged values are translated |
| [docs/security.md](docs/security.md) | Users, roles and permissions from the UML model; security measures of each framework |
| [docs/frameworks/django.md](docs/frameworks/django.md) | The generated Django project |
| [docs/frameworks/fastapi-react.md](docs/frameworks/fastapi-react.md) | The generated API and user interface |
| [docs/frameworks/spring-boot.md](docs/frameworks/spring-boot.md) | The generated Spring Boot API (with the same user interface) |
| [docs/frameworks/pyramid.md](docs/frameworks/pyramid.md) | The legacy Pyramid scaffold |
| [docs/deployment.md](docs/deployment.md) | Deploying the generated applications: checklist, Docker Compose, hosting platforms, Linux server with systemd + Nginx |
| [docs/releasing.md](docs/releasing.md) | Versions, the changelog and publishing a release of uml2fmw |
| [examples/README.md](examples/README.md) | 13 example models (store, clinic, school, HR, hotel, tickets, blog, issue tracker, restaurant, car rental, warehouse, help desk, library) with class diagrams |

## Project layout

```
uml2fmw/
  cli.py                  command line interface
  generator.py            copies the scaffolds and renders their templates (*.u2p: Chameleon, *.j2: Jinja2)
  readers/                xmi.py (XMI 2.x), visual_paradigm.py (VP XML), mermaid.py (Markdown) -> models.Project
  models/                 format-independent UML model (classes, attributes, associations...)
  mapping/                schema.py (framework-independent tables/fields), security.py (roles/permissions),
                          api.py (REST API contract), python.py (Python source helpers)
  targets/                one folder per target (django, fastapi, spring, pyramid, react): __init__.py declares
                          it (frontends, command line options), context.py prepares the template variables and
                          scaffold/ holds the project templates
examples/                 example models (generated by tools/build_examples.py, except library.uml and library.md)
tests/                    pytest suite: tests/core (readers, generator, CLI...) and tests/targets/<name>, one
                          folder per target whose slow tests generate and run an application per example;
                          tests/targets/react/e2e tests the React interface against the APIs
tools/build_examples.py   builds the example models and examples/README.md
tools/release_notes.py    checks CHANGES.rst and extracts a release's notes (used by the release workflow)
```

## Development

```bash
pip install -e ".[testing]"
pytest -m "not slow"         # fast tests
pytest                       # also generates and runs every example (Django, FastAPI, Spring Boot, React, Pyramid)
pytest tests/targets/django  # everything about one target (also tests/targets/{fastapi,spring,pyramid,react})
python tools/build_examples.py   # after changing the examples
```

Record user-visible changes under *Unreleased* in [CHANGES.rst](CHANGES.rst). Releases are made by pushing a
`vX.Y.Z` tag, and the version comes from that tag; see [docs/releasing.md](docs/releasing.md).

The slow tests need the frameworks installed (`pip install -e ".[testing]"` installs Django, FastAPI and their
dependencies; add `[testing,pyramid]` for Pyramid), Node.js/npm for the React builds and end-to-end tests, and a
JDK 21 for Spring Boot; missing tools make the corresponding tests skip.

The applications' tests also run on PostgreSQL (13 or newer). Point `UML2FMW_TEST_POSTGRES_URL` at a server whose
user can create databases, for example `postgresql://postgres:secret@localhost:5432/postgres`; the
`uml2fmw_test_*` databases on it are dropped and created again on every run. Without the variable, Python 3.12
can start an embedded server instead (`pip install -e ".[postgres]"` installs `pgserver`, which has no wheels for
3.13 and newer); without either, the PostgreSQL tests skip.
