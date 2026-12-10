# CLAUDE.md

This file gives Claude Code guidance for working in this repository.

## What this project is

`uml2fmw` is a code generator: it reads a UML class model (XMI 2.x, a Visual Paradigm XML export or a Markdown file with a Mermaid class
diagram) and generates a
complete web application skeleton for Django, FastAPI (+ React), Spring Boot (+ React) or Pyramid (legacy). Every
generated app includes sign-in, role-based access control (roles and permissions come from UML tagged values), an
audit log, tests, a Dockerfile, docker-compose and a GitHub Actions workflow.

The generator itself is Python 3.12+, tested on 3.12 to 3.15 (dependencies: chameleon, Jinja2, lxml, PyYAML). The
*generated* applications target Python 3.10+, Java 21 and Node.js 20.19+.

## Commands

```bash
pip install -e ".[testing]"                 # dev install (add ,pyramid,postgres for those tests)
UML2FMW_TEST_POSTGRES_URL=postgresql://postgres:secret@localhost:5432/postgres \
  pytest tests -k postgresql                  # PostgreSQL tests on an existing server (see below)
pytest -m "not slow"                        # fast unit tests: readers, mapping, generator
pytest                                      # also generates and runs an app per example and framework
pytest tests/targets/django                 # everything about one target (its slow tests run too)
pytest tests/targets/django -m "not slow"   # only its fast tests
pytest tests/targets/django/test_django_mapping.py -k name   # single file / single test
python tools/build_examples.py              # rebuild examples/ and examples/README.md
python tools/build_examples.py --check      # what test_examples_are_up_to_date runs
python tools/release_notes.py 0.7.0         # notes of a release from CHANGES.rst (fails if undated)
python tools/release.py 0.8.0 --dry-run     # check and show a release; without --dry-run it commits and tags (no push)

uml2fmw examples/library.uml --framework django       # -> generated/library/
uml2fmw examples/library.md --diagram Catalog -f django  # Markdown model with Mermaid diagrams
uml2fmw examples/library.uml --framework fastapi      # backend/ + frontend/ (React)
uml2fmw examples/library.uml --framework spring --frontend none --java-package com.acme.lib
uml2fmw MODEL -f django --compile -v                  # syntax-check generated Python, debug logging
```

Lint: flake8 with `max-line-length = 120` (configured in `setup.cfg`; the `scaffold` folders under `uml2fmw/targets` are excluded).

The tests mirror the code: `tests/core/` (readers, mapping, generator, CLI, release notes and release script, registry and
isolation of the targets) and one folder per target, `tests/targets/<name>/` (mapping, layout and the `*_examples.py` slow
tests). `tests/support.py` has the helpers they share and `tests/conftest.py` their fixtures. Slow tests (marker
`slow`) run generated projects in subprocesses and skip automatically when a tool is missing (Django, FastAPI,
Pyramid, npm, java, PostgreSQL). npm packages are cached in `~/.cache/uml2fmw-tests`. `tests/targets/react/e2e/`
holds Vitest end-to-end tests of the React UI that run against a live FastAPI or Spring Boot backend started by
`test_react_end_to_end`.

The PostgreSQL tests use the server in `UML2FMW_TEST_POSTGRES_URL` (PostgreSQL 13+; its user must be able to create
databases; the `uml2fmw_test_*` databases on it are dropped and created again on every run). Without the variable
they start an embedded server from the `pgserver` package (only installable on Python 3.12: it has no wheels for
3.13+); without either they are skipped.

CI (`.github/workflows/tests.yml`): flake8 and the fast tests on Python 3.12, 3.13, 3.14 and 3.15; the full suite
(with a PostgreSQL service container) on 3.12 only.

## Architecture

The pipeline is: **model file → reader → `models.Project` → framework context builder → scaffold rendering**.

1. **Readers** (`uml2fmw/readers/`): `load_project()` detects the format from the content, not the extension (a
   fenced `mermaid` block means Markdown, a leading `<` XML), and parses XML safely (no entity resolution, no
   network). `xmi.py` handles XMI 2.x from Papyrus, Enterprise Architect, MagicDraw, StarUML, etc.;
   `visual_paradigm.py` handles the VP XML export; `mermaid.py` reads the `classDiagram` blocks of a Markdown file
   with its own line-based parser for the subset of the syntax that describes a model (anything else that would
   change the model is an error with the line) plus an optional `yaml uml2fmw` block after each diagram for what
   Mermaid cannot express (tagged values, roles...). `--diagram` chooses among several diagrams.
2. **Model** (`uml2fmw/models/`): format-independent UML objects (classes, attributes, associations,
   generalizations, enumerations, stereotypes, tagged values). Collections use `containers.py` (`ListBase`,
   `DictBase`...): iterating yields items, and they support `filter(attr[, value])` / `find(attr, value)`, which
   the templates rely on.
3. **Mapping** (`uml2fmw/mapping/`): the framework-independent decisions, which the targets translate.
   - `schema.py` takes all relational decisions once (field types, options, PKs, FK placement, names, clashes)
     using Django field vocabulary (`CharField`, `ForeignKey`...). Rules are documented in `docs/mapping.md`.
   - `security.py` derives roles/permissions from tagged values (`roles`, `view_roles`, `create_roles`,
     `update_roles`, `delete_roles`); see `docs/security.md`.
   - `api.py` defines the REST API contract shared by the `fastapi` and `spring` targets, which is why one React
     frontend (the `react` target, built from `context['app']`) works with both backends.
   - `python.py` has the Python source helpers shared by the Python targets.
4. **Targets** (`uml2fmw/targets/<name>/`, one folder per framework plus one for the React frontend):
   `__init__.py` declares `TARGET` (a `Target` from `targets/base.py`: name, kind, supported frontends, default
   frontend and the command line `Option`s that only concern it), `context.py` has `template_context(project,
   **options)` returning the extra template variables (the frontend's also receives the framework's context) and
   `scaffold/` holds the project templates. `targets/__init__.py` registers them in an explicit list and checks
   that they are consistent. A target never imports another one (a test checks it) and receives only the options
   it declares.
5. **Generator** (`generator.py`): copies the target's `scaffold/` (and the frontend's into `frontend/`), renames
   `+package+` folders to the project package, applies `path_replacements` (e.g. `+javapath+` → `com/example/shop`),
   renders templates, tidies whitespace, and writes a `.uml2fmw` marker file. An existing output folder is only
   overwritten if it contains that marker (or with `--force`). It rejects options of a target that is not being
   generated.
6. **Configuration** (`uml2fmw/config.yml`): default framework, template engines per extension, and the package
   placeholder. The default framework is `pyramid`; frameworks, frontends and options come from the targets.

### Scaffold templates

- `*.u2p` files are rendered with **Chameleon** (`PageTemplate`); `*.j2` files with **Jinja2**. The extension is
  removed after rendering; any other file is copied verbatim.
- Jinja2 uses custom delimiters so they don't clash with Python/TSX/HTML: `[[ expr ]]`, `[% stmt %]`, `[# comment #]`,
  with `StrictUndefined` (undefined variables are errors), `trim_blocks` and `lstrip_blocks`.
- `file_expansions` in a context maps a filename token to a list of `(value, extra_vars)`, rendering one file per
  item (e.g. `+model+.py` → `book.py`, `author.py`).
- Prefer `.j2` for new templates; `.u2p` remains mostly in the Django and Pyramid scaffolds.

## Conventions

- Source files start with `# -*- coding: utf-8 -*-` and a module docstring; code, comments, docs and messages are
  in English.
- Keep framework-independent logic in `mapping/` (`schema.py`, `security.py`, `api.py`); framework modules only
  translate it into their own syntax and never import each other. A mapping change usually needs updates in all
  adapters plus `docs/mapping.md`.
- When changing a scaffold, regenerate an example and run its slow test for that framework
  (e.g. `pytest tests/targets/django -k library`).
- After changing the example models or their builder, run `python tools/build_examples.py` so the
  `test_examples_are_up_to_date` check passes. `examples/library.uml` is hand-maintained.
- Record user-visible changes in `CHANGES.rst`, under *Unreleased*, grouped by Added/Changed/Deprecated/Removed/
  Fixed/Security (Keep a Changelog). **Claude Code: every user-visible change you make (a feature, an option, a
  changed or fixed behaviour, a removal, a security fix) gets an entry there, in the same change and written for
  users, not as a copy of what you did; changes that users cannot notice (tests, refactors, internal docs) do not.**
  Never rename *Unreleased* to a version, create a tag or push: that is `python tools/release.py X.Y.Z` run by the
  maintainer (see `docs/releasing.md`).
- Packaging is `pyproject.toml`; the version comes from the git tag `vX.Y.Z` (setuptools-scm), so never write a
  version in the code. Releases: `docs/releasing.md` and `.github/workflows/release.yml`.
- `generated/` is the default output directory and is not part of the source tree.
- `uml2fmw/uml2pyramid.py` is a backwards-compatible wrapper around the CLI; don't add features there.
