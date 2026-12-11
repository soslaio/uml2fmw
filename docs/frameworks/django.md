# Django

```bash
uml2fmw model.xmi --framework django
```

Generates a Django 4.2+ project with one application holding the models of the UML model, the admin, and
list/detail/create/update/delete pages for each model, protected by sign-in and role-based permissions. The mapping
of UML elements to models and fields is in [../mapping.md](../mapping.md); users, roles and security measures in
[../security.md](../security.md); deployment in [../deployment.md](../deployment.md#django).

## Running it

```bash
cd generated/<package>
python -m venv .venv
source .venv/bin/activate                  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python manage.py migrate                   # creates the tables (SQLite file db.sqlite3) and the role groups
python manage.py createsuperuser           # the first administrator
python manage.py runserver
```

* Pages: http://127.0.0.1:8000/ (sign in first)
* Admin: http://127.0.0.1:8000/admin/ (users and their roles, audit log)
* Tests: `python manage.py test`

## Layout

```
<package>/
  manage.py
  requirements.txt         Django, dj-database-url, WhiteNoise, Gunicorn, psycopg, django-axes, argon2-cffi
                           (+ Pillow for images)
  README.md                how to run it, roles and permissions, settings, and the warnings of the generator
  Dockerfile               production image (Gunicorn + WhiteNoise; runs migrate and ensure_admin at startup)
  docker-compose.yml       application + PostgreSQL
  .env.example             settings read by docker compose
  .github/workflows/ci.yml tests, migrations check, check --deploy, pip-audit
  config/                  settings, root URLs, WSGI/ASGI entry points, security.py (Content-Security-Policy)
  templates/               sign-in, password change, locked account and 403 pages
  audit/                   audit log: model, signals (changes and sign-ins), read-only admin
  <package>/
    models.py              choices (TextChoices) and models
    admin.py               a ModelAdmin per concrete model (list_display, search_fields, list_filter)
    forms.py               a ModelForm per model with pages (HTML5 date/time inputs)
    views.py, urls.py      home page + list/detail/create/update/delete pages (class-based generic views
                           requiring the permission of each action)
    roles.py               roles and permissions generated from the UML model
    security.py            keeps a group per role with the permissions of roles.py (after every migrate)
    management/commands/ensure_admin.py   first administrator from ADMIN_USERNAME/ADMIN_PASSWORD
    templates/<package>/   generic templates shared by every model
    static/<package>/      stylesheet
    tests.py               tests of the pages, the permissions of each role, sign-in and the admin
    migrations/            0001_initial.py, the initial migration (commit it); later changes need makemigrations
```

## Pages

| URL | Page |
| --- | --- |
| `/` | Links to the list of each model with pages |
| `/<model>/` | Paginated list (25 per page) |
| `/<model>/add/` | Creation form |
| `/<model>/<pk>/` | Detail, with edit and delete buttons |
| `/<model>/<pk>/edit/` | Edition form |
| `/<model>/<pk>/delete/` | Confirmation; objects still referenced by others (`PROTECT`) show a message instead |

`<model>` is the model name in kebab-case (`OrderItem` -> `order-item`). Only the `view_class` classes get pages
when the model has that stereotype; the admin always has every concrete model. Sign-in and password change are at
`/accounts/login/` and `/accounts/password/`.

## Users and roles

Every page requires signing in, and the permission of its action (`view`, `add`, `change`, `delete`) on its model.
Each role of the UML model (tagged value `roles`; by default `admin`, `editor` and `viewer`) is a Django group;
`roles.py` says which roles may view, create, update and delete each model (tagged values `view_roles`,
`create_roles`, `update_roles`, `delete_roles`), and the groups' permissions are updated from it after every
`migrate`. Links and buttons the user can't use are hidden.

Administrators (superusers or members of the `admin` group, who become staff automatically) manage the users in
the admin site: create them, set their groups (roles), deactivate them. The admin site also shows the audit log
(read-only). See [../security.md](../security.md) for the tagged values and the security measures (Argon2,
django-axes lockout, session duration, CSRF, Content-Security-Policy, HSTS, audit log).

## Settings

| Environment variable | Default | Description |
| --- | --- | --- |
| `DJANGO_SECRET_KEY` | development key (only when `DJANGO_DEBUG` is true) | Secret key: required in production, a long random value |
| `DJANGO_DEBUG` | `true` | `false` in production |
| `DJANGO_ALLOWED_HOSTS` | (none) | Comma separated host names of the site |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | (none) | Origins of the site when served over HTTPS, e.g. `https://example.com` |
| `DJANGO_HTTPS` | `false` | `true` behind a proxy that terminates HTTPS: secure cookies, HSTS and redirection to HTTPS |
| `DJANGO_HSTS_SECONDS`, `DJANGO_HSTS_PRELOAD` | `31536000`, `false` | HSTS duration and preload request (with `DJANGO_HTTPS`) |
| `DJANGO_SESSION_HOURS` | `8` | Session duration |
| `DJANGO_LOGIN_MAX_FAILURES`, `DJANGO_LOGIN_LOCK_MINUTES` | `5`, `15` | Account lock after failed sign-ins |
| `DATABASE_URL` | `sqlite:///db.sqlite3` | Database, e.g. `postgres://user:password@host:5432/name` |
| `ADMIN_USERNAME`, `ADMIN_PASSWORD`, `ADMIN_EMAIL` | (none) | First administrator, created by `python manage.py ensure_admin` when there is none |

## Customizing

The generated code is a starting point: edit it freely, but keep in mind that generating the application again
**replaces the whole folder**. A practical workflow:

1. Generate the application and commit it to its own repository.
2. Customize it there.
3. When the UML model changes, generate it again into a temporary folder and merge the differences: copy the new
   `models.py` and run `makemigrations` to get the migration of the change, and keep your own `migrations/` folder
   (the generated `0001_initial.py` describes the whole model, not the change).

Common changes:

* `__str__` of the models: the generator uses the first text field named `name`, `title`... or the first text field.
* `list_display`, `search_fields` and `list_filter` in `admin.py`.
* The templates in `templates/<package>/` (they use a small stylesheet, no JavaScript framework).
* Access rules: change the tags in the UML model, or `roles.py` (then run `migrate` to update the groups). For rules
  per object (e.g. "only the author can edit"), filter `get_queryset()` in `views.py`.
