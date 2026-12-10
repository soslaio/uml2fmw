# Using uml2fmw

uml2fmw reads a UML class model and generates the skeleton of a web application: models/tables, forms or API
schemas, pages or endpoints, tests and deployment files.

## Installation

Python 3.12+ is required to run the generator (tested on 3.12 to 3.15). The generated applications have their own
requirements: Python 3.10+ for the Python ones, Java 21+ for the Spring Boot ones, and Node.js 20.19+ for the React
frontends.

```bash
git clone https://github.com/soslaio/py2fmw.git
cd py2fmw
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install .                    # or: pip install -e ".[testing]" to work on uml2fmw itself
uml2fmw --version
```

## Quick start

```bash
uml2fmw examples/library.uml --framework django
uml2fmw examples/library.uml --framework fastapi
uml2fmw examples/library.uml --framework spring
```

Each command creates `generated/library/`; its `README.md` explains how to run it. The [examples](../examples/README.md)
folder has twelve more models of different kinds of systems.

## Command line

```
uml2fmw MODEL_FILE [--framework {django,fastapi,pyramid,spring}] [--frontend {react,none}]
                   [--java-package PACKAGE] [--output DIR] [--force] [--compile] [--show-code] [--show-object]
                   [-v | -q] [--version]
```

| Option | Description |
| --- | --- |
| `MODEL_FILE` | UML model: XMI 2.x (`.xmi`, `.uml`, `.xml`) or Visual Paradigm XML export. The format is detected from the content |
| `-f`, `--framework` | `django`, `fastapi`, `spring` (Spring Boot) or `pyramid`. Default: `default_framework` in `uml2fmw/config.yml` (`pyramid`, for compatibility) |
| `--frontend` | For the API frameworks (`fastapi`, `spring`): `react` (default) or `none` (API only) |
| `--java-package` | Java package of the `spring` application, e.g. `org.acme.library`. Default: `com.example.<package>` |
| `-o`, `--output DIR` | Folder where the application folder is created. Default: `./generated` |
| `--force` | Replace the application folder even if it wasn't created by uml2fmw |
| `--compile` | Check the syntax of the generated Python files |
| `-c`, `--show-code` | Print the generated code |
| `--show-object` | Print the classes read from the model (useful to check how a model is understood) |
| `-v` / `-q` | More / less output |

The application is written to `<output>/<package>`, `<package>` being the model name in snake_case (`Online Store`
-> `online_store`). Generating again **deletes and recreates that folder**; folders not created by uml2fmw (they have
no `.uml2fmw` file) are never deleted unless `--force` is given.

Exit codes: `0` success, `1` `--compile` found errors, `2` invalid input (unknown format, unreadable file...).

`python -m uml2fmw ...` works as well. The old `python uml2fmw/uml2pyramid.py [-c] [-o] [--compile] FILE` script
still generates Pyramid applications (`-o` meaning `--show-object` there).

## Model files

### XMI 2.x

XMI is the standard interchange format of UML. How to get an XMI 2.x file from common tools (menu names vary
between versions):

| Tool | How |
| --- | --- |
| Eclipse Papyrus | The `.uml` file of the model is already XMI: use it directly |
| Enterprise Architect | Select the package, then *Publish > Export XML* (*Export Package to XMI*), format *XMI 2.1* |
| MagicDraw / Cameo | *File > Export To > Eclipse UML2 XMI File* (or the *UML 2.x XMI* export) |
| StarUML | Install the *XMI* extension, then *File > Export > XMI* |
| Visual Paradigm | *Project > Export > XMI*, version 2.1 (or use the XML export, below) |
| Modelio | *Export > XMI* on the model |

XMI 1.x files (UML 1.x tools such as ArgoUML) are not supported: the generator stops with an explanatory message.

### Visual Paradigm XML

The *Project > Export > XML* file of Visual Paradigm, the format of the first versions of uml2fmw, is still read.

## Modelling tips

* **Classes and attributes**: give every attribute a type. UML primitive types (`String`, `Integer`, `Boolean`,
  `Real`, `UnlimitedNatural`) work everywhere; define primitive types or data types named `Date`, `DateTime`,
  `Time`, `Decimal`, `Text`, `Email`, `URL`, `UUID`, `JSON`, `File`... for the rest (see the table in
  [mapping.md](mapping.md#types)). An attribute typed by a class is a reference to it.
* **Multiplicity**: `0..1` makes an attribute optional; `*` on an association end makes it "many".
* **Associations**: name the ends (roles): they become field names (`publisher`) and reverse names (`books`). Use
  composition (filled diamond) for parts that belong to a whole: they are deleted with it.
* **Primary keys**: classes get an automatic `id`; mark an attribute as ID (`isID`) to use it instead.
* **Enumerations** become choices.
* **Comments** on classes and attributes become documentation/help texts.
* **Tagged values** refine the result (`max_length`, `unique`, `verbose_name`, `ordering`, `on_delete`,
  `field_type`...). In XMI they are the properties of applied stereotypes: create a small profile with, for
  example, a `Model` stereotype for classes and a `Field` stereotype for attributes and association ends, with the
  tags you need as stereotype attributes. Enterprise Architect's own tagged values are read as well.
* The **`view_class`** stereotype on some classes limits the pages/menu entries to them.
* **Access control**: the tagged value `roles` of the model declares the roles of the application, and
  `view_roles`, `create_roles`, `update_roles`, `delete_roles` (model or classes) what each one can do. See
  [security.md](security.md).

Check how a model is understood with `--show-object`, and read the warnings: everything the generator can't map
cleanly is reported.

## Workflow

The generated application is a starting point, meant to be customized. Because generating again replaces the
folder:

1. Generate the application and put it under version control (its own repository).
2. Customize it there (business rules, layout, finer access rules...).
3. When the UML model changes, generate it into a temporary folder (`-o /tmp/new`) and merge the relevant changes
   (models and migrations) into your repository.

## Configuration

`uml2fmw/config.yml` sets the default framework, the scaffold folder of each framework and frontend, and the template
engine of each template extension (`.u2p`: Chameleon, `.j2`: Jinja2 with `[[ ]]`/`[% %]` delimiters). Adding a
framework means adding a scaffold folder under `uml2fmw/scaffolds/`, registering it there and, usually, a module in
`uml2fmw/frameworks/` that prepares the template variables (see `django.py` and `fastapi.py`, both based on the
framework-independent schema of `schema.py`; `api.py` adds the REST API contract shared by FastAPI and Spring Boot,
and `security.py` the roles and permissions). Options of the command line that only concern one framework reach it
as `options` (e.g. `java_package`).

Scaffold file and folder names may contain placeholders: `+package+` (the package name), tokens of the framework's
`file_expansions` that render one file per item (`routers/+model+.py` -> `routers/book.py`...; Spring Boot uses
`+Entity+`, `+Model+` and `+Enum+`), and folder tokens of `path_replacements` (`+javapath+` -> `com/example/library`).

## Troubleshooting

| Problem | Solution |
| --- | --- |
| `Unknown model format` | The file isn't XMI 2.x nor a Visual Paradigm XML export; export it again (see above) |
| `XMI 1.x (UML 1.x) is not supported` | Export as XMI 2.x, or open the model in a UML 2 tool and export it from there |
| `... already exists and was not generated by uml2fmw` | Choose another `--output`, remove the folder, or use `--force` |
| Warnings about unknown types | Use one of the type names of [mapping.md](mapping.md#types) or the `field_type` tagged value |
| A class or association is missing | Run with `--show-object` and `-v`: associations with ends outside the file or with more than two ends are ignored, with a warning |
