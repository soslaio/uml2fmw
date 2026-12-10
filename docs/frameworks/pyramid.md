# Pyramid

```bash
uml2fmw model.xml --framework pyramid     # the default framework
```

The original target of uml2fmw: a Pyramid 2 application (`pyramid>=2.0,<3`) with SQLAlchemy models, colander
schemas and deform forms for the classes with the `view_class` stereotype. It is kept for existing users; new projects
should prefer [Django](django.md) or [FastAPI + React](fastapi-react.md).

The scaffold is driven by tagged values, documented (in Portuguese) in
[Mapeamento UML-SQLAlchemy-Deform.txt](../Mapeamento%20UML-SQLAlchemy-Deform.txt):

* classes: `tablename`, `title`, `polymorphic_on`/`polymorphic_identity` (single table inheritance), stereotype
  `view_class` (gets a form page);
* attributes: `primary_key`, `nullable`, `ForeignKey` (`table.column`), colander options (`title`, `description`,
  `missing_msg`, `validator`, `exclude`, `default`) and the widget (`widget` + `widget:<option>` tags);
* types are written in SQLAlchemy syntax (`String(100)`, `Numeric(10, 2)`); UML types (`Real`, `Date`,
  enumerations...) are translated.

Limitations: only to-one associations are generated, and class and attribute names are used as they are (they must
be valid Python identifiers).

## Users and roles

The application uses Pyramid 2's security policy: every page requires signing in (`/login`), and the form of each
class requires the `<class>:create` permission. The roles and their permissions come from the same tagged values
as the other frameworks (`roles`, `view_roles`, `create_roles`, `update_roles`, `delete_roles`, see
[../security.md](../security.md)) and are generated into `permissions.py`.

There are no user administration pages: users are managed with a command line script:

```bash
<package>_users development.ini add alice --roles editor     # asks for the password
<package>_users development.ini list
<package>_users development.ini roles alice --roles viewer
<package>_users development.ini password alice
<package>_users development.ini deactivate alice
```

Security measures: Argon2 password hashes (at least 10 characters), account lock for 15 minutes after 5 failed
sign-ins, signed `HttpOnly` session cookies (`Secure` in `production.ini`) lasting 8 hours and ended by a password
change, CSRF tokens in every form, security headers, and an audit log of sign-ins and sign-outs (`audit_log`
table). The Content-Security-Policy allows inline scripts, which deform's widgets need.

## Running it

```bash
cd generated/<package>
python -m venv .venv && source .venv/bin/activate
pip install -e ".[testing]"
ADMIN_USERNAME=admin ADMIN_PASSWORD='a long unique password' initialize_<package>_db development.ini
pserve development.ini
pytest                               # tests
```

`development.ini` has a random session secret; `production.ini` reads it from the `SESSION_SECRET` environment
variable. See [../deployment.md](../deployment.md#pyramid) for production.
