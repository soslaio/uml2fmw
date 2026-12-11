# FastAPI + React

```bash
uml2fmw model.xmi --framework fastapi                   # API + React user interface
uml2fmw model.xmi --framework fastapi --frontend none   # API only
```

FastAPI has no template system of its own, so the user interface is a separate single-page application: the
generator creates a REST API (FastAPI, SQLAlchemy 2.0, Pydantic v2, Alembic) in `backend/` and a React +
TypeScript application (Vite, React Router) in `frontend/`. In production the API also serves the built frontend,
so the application is deployed as a single unit (see [../deployment.md](../deployment.md#fastapi--react)). Users
sign in, and what they can do depends on their roles (see [../security.md](../security.md)).

The mapping of UML elements to tables, schemas and inputs is in [../mapping.md](../mapping.md#fastapi-sqlalchemy--pydantic).

## Requirements

* Python 3.10+
* Node.js 20.19+ (or 22.12+) and npm, for the frontend

## Running it

API (first terminal):

```bash
cd generated/<package>/backend
python -m venv .venv
source .venv/bin/activate                       # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
alembic upgrade head                            # creates the tables (SQLite file backend/app.db)
python -m app.manage create-admin admin         # first administrator (asks for a password)
uvicorn app.main:app --reload
```

User interface (second terminal):

```bash
cd generated/<package>/frontend
npm install
npm run dev
```

* User interface: http://localhost:5173 (the development server forwards `/api` and `/docs` to port 8000); sign in
  with the administrator, then create the other users in *Users*
* Interactive API documentation (Swagger UI): http://127.0.0.1:8000/docs
* API tests: `pytest` in `backend/`
* Type check and production build of the frontend: `npm run build` in `frontend/`

## Layout

```
<package>/
  README.md
  Dockerfile, docker-compose.yml, .env.example
  .github/workflows/ci.yml   tests, migrations check, frontend build, pip-audit and npm audit
  backend/
    requirements.txt, requirements-dev.txt, pytest.ini, alembic.ini
    app/
      main.py            FastAPI application; serves frontend/dist when it exists
      config.py          settings from environment variables
      manage.py          create-admin / ensure-admin commands
      database.py        engine (foreign keys enabled on SQLite), sessions, declarative base
      enums.py           enumerations
      models.py          SQLAlchemy models
      schemas.py         Pydantic schemas (<Model>Create, <Model>Update, <Model>Read)
      crud.py            generic database operations
      routers/<model>.py endpoints of each model, each one checking the permission of its action
      security/          users, roles, sessions (auth.py), passwords (Argon2), permissions.py (generated from
                         the model), audit log, security headers, /api/auth, /api/users, /api/roles, /api/audit
    migrations/          Alembic environment; versions/0001_initial.py creates the tables
    tests/               test_api.py: round trip and permissions of every model; test_security.py: sign-in,
                         sessions, CSRF, lockout, users, audit log, headers
  frontend/
    package.json, vite.config.ts, tsconfig.json, index.html
    src/
      App.tsx            routes
      api.ts             API client (session cookie, CSRF token, redirection to the sign-in page)
      auth.tsx           current user and permissions
      config.ts          types of the model configuration
      components/        generic pages (home, list, detail, form), inputs, sign-in and password pages,
                         admin/ (users, audit log)
      generated/         models.ts (configuration) and types.ts (API types) generated from the UML model
      styles.css
```

## API

For each concrete model, under `/api/<models>` (plural, kebab-case: `/api/books`, `/api/order-items`):

| Request | Description |
| --- | --- |
| `GET /api/books?offset=0&limit=25` | `{"items": [...], "total": n}` (`limit` up to 1000) |
| `POST /api/books` | Create; body: `BookCreate`; `201` with the created object |
| `GET /api/books/{pk}` | Read |
| `PATCH /api/books/{pk}` | Update the fields sent; body: `BookUpdate` |
| `DELETE /api/books/{pk}` | Delete; `204` |
| `GET /api/health` | `{"status": "ok"}` |

Every request needs a signed-in user with the permission of the action (see *Access control* below). Related
objects are written by primary key and read as references:

```bash
curl -c cookies -X POST localhost:8000/api/auth/login -H 'Content-Type: application/json' \
     -d '{"username": "admin", "password": "..."}'          # returns "csrf_token": "..."
curl -b cookies -X POST localhost:8000/api/books -H 'Content-Type: application/json' -H 'X-CSRF-Token: ...' \
     -d '{"title": "The Dispossessed", "isbn": "9780060512750", "price": "12.50",
          "author_ids": [1], "publisher_id": 1}'
```

Response (`201 Created`):

```json
{"id": 1, "title": "The Dispossessed", "isbn": "9780060512750", "pages": null, "price": "12.50", "keywords": [],
 "authors": [{"pk": 1, "label": "Ursula K. Le Guin"}],
 "publisher_id": 1, "publisher": {"pk": 1, "label": "Penguin"},
 "sequel_of_id": null, "sequel_of": null}
```

Errors:

| Status | When | Body |
| --- | --- | --- |
| `401` | Not signed in, or the session ended | `{"detail": "Authentication required."}` |
| `403` | No permission, or missing/wrong CSRF token | `{"detail": "You don't have permission to delete books."}` |
| `404` | Unknown object | `{"detail": "Book 7 not found."}` |
| `422` | Invalid data, unknown related objects | `{"detail": [{"type": "missing", "loc": ["body", "isbn"], "msg": "Field required", ...}]}` |
| `409` | A database constraint is violated: duplicated unique value, deleting an object that others reference (`PROTECT`) | `{"detail": "The data violates a database constraint. (UNIQUE constraint failed: book.isbn)"}` |

## Access control

Users sign in with `POST /api/auth/login`; the session is kept on the server and identified by an `HttpOnly` cookie.
Each endpoint of the models requires the permission of its action (`view`, `create`, `update`, `delete`) for that
model; the roles having each permission are generated from the tagged values of the UML model into
`app/security/permissions.py`. The `admin` role can do everything and manages the users. The endpoints
(`/api/auth/*`, `/api/users`, `/api/roles`, `/api/audit`), the security measures and the tagged values are
described in [../security.md](../security.md).

Administrators are created with `python -m app.manage create-admin <username>`, or by `ensure-admin` from
`ADMIN_USERNAME`/`ADMIN_PASSWORD` when there is none (the Docker image runs it at startup).

## User interface

| Route | Page |
| --- | --- |
| `/login` | Sign in (any other page leads here when the user isn't signed in, and back afterwards) |
| `/` | Models of the menu (the `view_class` classes, or all of them) that the user may view |
| `/<models>` | Paginated list |
| `/<models>/new` | Creation form |
| `/<models>/<pk>` | Detail, with links to the related objects, edit and delete buttons |
| `/<models>/<pk>/edit` | Edition form |
| `/account/password` | Change the own password |
| `/admin/users`, `/admin/users/new`, `/admin/users/<id>` | Users: roles, activation, password (admins) |
| `/admin/audit` | Audit log (admins) |

The pages are generic components configured by `src/generated/models.ts` (labels, input types, required fields,
options of the selects, relationships). Validation errors returned by the API are shown next to the fields. Buttons
and menu entries the user has no permission for are hidden. The page is served with a strict Content-Security-Policy
(no inline scripts or styles).

## Settings

| Environment variable | Default | Description |
| --- | --- | --- |
| `DATABASE_URL` | `sqlite:///backend/app.db` | Database, e.g. `postgresql+psycopg://user:password@host:5432/name` (`postgres://` and `postgresql://` URLs are accepted) |
| `CORS_ORIGINS` | (none) | Comma separated origins allowed to call the API from other domains (not needed when the frontend is served by the API or by the development proxy) |
| `FRONTEND_DIST` | `frontend/dist` | Built frontend served at `/` |
| `SQL_ECHO` | `false` | Log the SQL statements |
| `APP_ENV` | `development` | `production`: secure cookies, HSTS, no `/docs`, `DATABASE_URL` required (set in the Docker image) |
| `COOKIE_SECURE` | `true` in production | Session cookie only sent over HTTPS |
| `SESSION_HOURS`, `SESSION_IDLE_MINUTES` | `8`, `60` | Session duration, and inactivity that ends it |
| `LOGIN_MAX_FAILURES`, `LOGIN_MAX_FAILURES_PER_IP`, `LOGIN_LOCK_MINUTES` | `5`, `50`, `15` | Lock after failed sign-ins |
| `MAX_REQUEST_BYTES` | `1048576` | Largest accepted request body |
| `API_DOCS` | `true` except in production | Interactive documentation at `/docs` |
| `ADMIN_USERNAME`, `ADMIN_PASSWORD` | (none) | First administrator (`python -m app.manage ensure-admin`) |

## Changing the models

The first migration (`backend/migrations/versions/0001_initial.py`) comes with the application: commit it.
After editing `backend/app/models.py` (or generating the application again from a changed UML model):

```bash
cd backend
alembic revision --autogenerate -m "describe the change"   # review the generated file
alembic upgrade head
```

Commit `backend/migrations/versions/`: the migrations are applied on deployment. Generating the application again
replaces the whole folder, migrations included, so keep your own copy in version control and merge the new
generated code into it (see the workflow in [django.md](django.md#customizing)).

`frontend/src/generated/` and the schemas/routers follow the models: when you add a field by hand, add it to
`models.py`, `schemas.py` and `src/generated/models.ts`.
