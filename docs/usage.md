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
folder has twelve more models of different kinds of systems, and a model written as Markdown with Mermaid diagrams
(`examples/library.md`, see [below](#markdown-with-mermaid-class-diagrams)).

## Command line

```
uml2fmw MODEL_FILE [--framework {django,fastapi,spring}] [--frontend {react,none}]
                   [--diagram N_OR_TITLE] [--name NAME] [--output DIR] [--force] [--compile] [--show-code] [--show-object]
                   [-v | -q] [--version] [--java-package PACKAGE]
```

| Option | Description |
| --- | --- |
| `MODEL_FILE` | UML model: XMI 2.x (`.xmi`, `.uml`, `.xml`), Visual Paradigm XML export or Markdown file with a Mermaid class diagram (`.md`). The format is detected from the content |
| `-f`, `--framework` | `django`, `fastapi` or `spring` (Spring Boot). Default: `default_framework` in `uml2fmw/config.yml` (`django`) |
| `--frontend` | For the API frameworks (`fastapi`, `spring`): `react` (default) or `none` (API only) |
| `--diagram` | Only for Markdown models with more than one class diagram: its position (starting at 1) or its title |
| `--java-package` | Only for `spring`: Java package of the application, e.g. `org.acme.library`. Default: `com.example.<package>` |
| `-n`, `--name NAME` | Name of the generated project: its folder, Python package and everything derived from them (database, containers, Django application label). Lowercase letters, digits and underscores, starting with a letter, at most 30 characters. Default: derived from the model name; a terminal is asked to confirm it |
| `-o`, `--output DIR` | Folder where the application folder is created. Default: `./generated` |
| `--force` | Replace the application folder even if it wasn't created by uml2fmw |
| `--compile` | Check the syntax of the generated Python files |
| `-c`, `--show-code` | Print the generated code |
| `--show-object` | Print the classes read from the model (useful to check how a model is understood) |
| `-v` / `-q` | More / less output |

The application is written to `<output>/<package>`, `<package>` being the name of the project. Unless you choose it,
it is derived from the model name in snake_case (`Online Store` -> `online_store`); a name longer than 30 characters
is shortened, dropping first the words that say nothing (`de`, `of`, `diagram`, `uml`...) and then the last words
(`Sistema de Anotação de Vocabulário de Inglês Diagrama UML` -> `sistema_anotacao_vocabulario`), and the shortened
name is logged. The limit keeps `<package>_<model>` table names under the 63 characters of PostgreSQL.

To choose the name, give `--name`, or set `package` in the model (the `yaml uml2fmw` block of a Markdown model, or the
`package` tagged value of the model in XMI and Visual Paradigm), so that every generation uses the same name; `--name`
wins over the model. When neither is given and uml2fmw runs in a terminal (and without `-q`), it shows the derived
name and lets you press Enter to accept it or type another; scripts and CI are never asked. A name that is not valid
(characters, length, Python keyword, standard library module such as `email`, or a name the application uses, such as
`django` or `tests`) is rejected with the reason, never changed silently. Generating again **deletes and recreates that folder**; folders not created by uml2fmw (they have
no `.uml2fmw` file) are never deleted unless `--force` is given.

Exit codes: `0` success, `1` `--compile` found errors, `2` invalid input (unknown format, unreadable file...).

`python -m uml2fmw ...` works as well.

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

### Markdown with Mermaid class diagrams

A Markdown file (a README, a design document) with a [Mermaid](https://mermaid.js.org/syntax/classDiagram.html)
`classDiagram` is a model: no UML tool needed, and GitHub draws the diagram. The format is recognized by the fenced
` ```mermaid ` block, whatever the file name.

````markdown
# Library

```mermaid
classDiagram
    class Book {
        <<view_class>>
        +String isbn
        +String title
        +Date published [0..1]
    }
    Author "1" --> "*" Book : books
```

```yaml uml2fmw
roles: [admin, librarian, reader]
classes:
  Book:
    attributes:
      isbn: {primary_key: true}
      title: {max_length: 200}
associations:
  Author.books: {inverse: author}
```
````

**What is read from the diagram** (see [mapping.md](mapping.md#mermaid-class-diagrams) for how each element maps):

* Classes, attributes written `[visibility]Type name` or, in UML notation, `[visibility]name: Type` (visibility is
  ignored; the same two forms are accepted for method parameters, and the return type may follow a colon) with an optional multiplicity after the
  name (`[0..1]`, `[*]`) and `$` for static, enumerations (`<<enumeration>>` with the literals as members),
  abstract classes (`<<abstract>>`), data types stored as JSON (`<<datatype>>`) and any other annotation as a
  stereotype (`<<view_class>>`).
* Relationships: `<|--` (inheritance), `*--` (composition), `o--` (aggregation), `-->`, `<--`, `<-->` and `--`
  (association), with quoted multiplicities (`"1"`, `"0..1"`, `"*"`, `"1..*"`, `"many"`) and a label after a colon.
  **The label is the role name of the end the arrow points to**: it becomes the field name and the reverse name, so
  write `Author --> Book : books` and not a verb. Without a multiplicity an end is `1`. A class used only in a
  relationship is created without attributes.
* Methods, written like attributes with parentheses: `[visibility]name(Type parameter, ...) ReturnType`, with `$` at
  the end for a static method and `*` for an abstract one (`+nextCode()$ String`, `+validate()*`). A parameter is
  `Type name` or only `name`, and may end with a multiplicity (`String tags [*]`). Each method becomes a method of
  the generated model class that raises an error saying it is not implemented yet (see
  [mapping.md](mapping.md#operations)).
* `note for Class "text"` is the documentation of the class.
* Comments (`%%`) and syntax that only changes the drawing (`direction`, `classDef`, `style`, `cssClass`, `click`,
  `link`, class labels, notes not attached to a class) are ignored. Dotted lines (dependencies, realizations) are
  ignored with a warning.
* Anything that would change the model is an error that names the line: types with arguments
  (`+String(50) name`: use `max_length` in the block), other generics (`~T~`; only collections such as `List~Type~` are read), namespaces and members without a type.

A class with methods:

```mermaid
classDiagram
    class Loan {
        +Integer days
        +lateFee(Integer days) Real
        +renew(Member who, String notes [*]) Boolean
        +nextCode()$ String
        +validate()*
    }
    class Member
    Member "1" --> "*" Loan : loans
```

**The metadata block.** Mermaid has nowhere to put tagged values, roles or the name of the other end of an
association, so they go in a fenced block with the info string `yaml uml2fmw`, right after the diagram it describes
(a file with several diagrams has one block for each; without a block the defaults are used):

| Key | Meaning |
| --- | --- |
| `project`, `author`, `documentation` | Name (default: the diagram title, the first `# heading` or the file name), author and description of the model |
| `package` | Name of the generated project (folder and package), instead of the one derived from the model name: see [usage](#command-line) |
| `roles`, `view_roles`, `create_roles`, `update_roles`, `delete_roles` | As in [security.md](security.md) |
| `classes` | By class name: `documentation`, `stereotypes` (a list), `attributes` (by attribute name: `documentation`, `stereotypes` and tagged values) and, for the other keys, class tagged values (`db_table`, `ordering`...). An enumeration accepts `documentation` |
| `associations` | By `Source.role` (the class the arrow starts from and its label) or `Source->Target` for an association without label: `inverse` (the role name of the source end, which becomes `related_name`), `documentation`, `stereotypes` and tagged values (`on_delete`...) |

The tagged values are the ones of [mapping.md](mapping.md#attribute-tagged-values); `primary_key: true` marks the
primary key and `default` gives the default value. YAML types are converted to text (`true`, `200`, a list becomes
`a, b`), so `unique: true` and `max_length: 200` work as written. A name that is not in the diagram is an error,
which catches typos.

**Several diagrams in one file.** Only `classDiagram` blocks count (flowcharts and other diagrams are ignored). With
more than one, choose with `--diagram` (a position starting at 1, or the title given in the block's front matter,
`---` `title: Loans` `---`); without it, the command lists them and stops. A value made only of digits is always a
position.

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

`uml2fmw/config.yml` sets the default framework, the template engine of each template extension (`.u2p`: Chameleon,
`.j2`: Jinja2 with `[[ ]]`/`[% %]` delimiters) and the package placeholder. The frameworks and the frontend are
*targets*, one folder each under `uml2fmw/targets/`:

```
uml2fmw/targets/<name>/
  __init__.py   TARGET = Target(...): what the target declares about itself
  context.py    prepares the template variables from the model
  scaffold/     the project templates
```

Adding a framework means adding that folder and registering `TARGET` in `uml2fmw/targets/__init__.py`. The
declaration (`uml2fmw/targets/base.py`) has:

| Field | Meaning |
| --- | --- |
| `name`, `kind` | The name used on the command line, and `framework` or `frontend` |
| `context` | Function that returns the template variables: `context(project, **options)` for a framework, `context(project, framework_context, **options)` for a frontend (React reads the API of the framework it is generated with) |
| `frontends`, `default_frontend` | Frameworks only: the frontends they accept (`--frontend`) and the one used by default |
| `folder` | Frontends only: the folder of the application where it is generated (default: its name) |
| `options` | Command line options that only concern this target (below) |

A target keeps to its own folder: it translates the framework-independent decisions of `uml2fmw/mapping/` (see
`django` and `fastapi`, both based on the schema of `mapping/schema.py`; `mapping/api.py` adds the REST API contract
shared by FastAPI and Spring Boot, and `mapping/security.py` the roles and permissions) and never imports another
target.

### Options of one target

A target declares its options with `Option(flag, dest, help, metavar)`: `spring` declares `--java-package`. The
command line lists them in a group named after the target (`uml2fmw --help`), and `context` receives them as keyword
arguments named `dest` (`java_package`), only when given. Giving the option of a target that is not being generated
(`--framework django --java-package org.acme`) is an error (exit code `2`) instead of being ignored; the Python API
(`Generator(options={...})`) applies the same rule. The target validates the values (an invalid Java package is
also exit code `2`).

Scaffold file and folder names may contain placeholders: `+package+` (the package name), tokens of the framework's
`file_expansions` that render one file per item (`routers/+model+.py` -> `routers/book.py`...; Spring Boot uses
`+Entity+`, `+Model+` and `+Enum+`), and folder tokens of `path_replacements` (`+javapath+` -> `com/example/library`).

## Troubleshooting

| Problem | Solution |
| --- | --- |
| `Unknown model format` | The file isn't XMI 2.x nor a Visual Paradigm XML export; export it again (see above) |
| `... has no Mermaid class diagram` | The Markdown file has no fenced `mermaid` block starting with `classDiagram` (the block must be closed and the first statement must be `classDiagram`) |
| `... has N class diagrams; choose one with --diagram` | Pass the position or the title of the diagram to generate |
| `line N: ... not supported` / `not recognized` | The diagram uses Mermaid syntax that uml2fmw doesn't read (generics, namespaces...); the message says what to write instead |
| `XMI 1.x (UML 1.x) is not supported` | Export as XMI 2.x, or open the model in a UML 2 tool and export it from there |
| `... already exists and was not generated by uml2fmw` | Choose another `--output`, remove the folder, or use `--force` |
| Warnings about unknown types | Use one of the type names of [mapping.md](mapping.md#types) or the `field_type` tagged value |
| A class or association is missing | Run with `--show-object` and `-v`: associations with ends outside the file or with more than two ends are ignored, with a warning |
