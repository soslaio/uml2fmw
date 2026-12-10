# Security: users, roles and permissions

Every generated application requires users to sign in, and what each user can do depends on its **roles**. The
roles and their permissions come from the UML model, so the same model gives the same access rules in every
framework. This page explains how to declare them, what each framework generates, and what remains to be done
before going to production.

## Roles and permissions in the UML model

Five tagged values describe the access rules:

| Tagged value | Where | Meaning |
| --- | --- | --- |
| `roles` | model | The roles of the application, e.g. `receptionist, doctor`. Default: `admin, editor, viewer` |
| `view_roles` | model or class | Roles allowed to list and read the objects |
| `create_roles` | model or class | Roles allowed to create objects |
| `update_roles` | model or class | Roles allowed to change objects |
| `delete_roles` | model or class | Roles allowed to delete objects |

* Values are lists of role names separated by commas, semicolons or spaces. `*` (or `all`) means every role;
  an **empty value** means only `admin`.
* The **`admin` role always exists** and can do everything, including managing the users and reading the audit
  log. It doesn't need to be listed.
* On the model, `*_roles` change the default of every class; on a class, they apply to that class and to its
  subclasses (unless a subclass has its own value).
* Without any tag: every role can view, `editor` (when it exists) can also create and update, and only `admin`
  can delete.
* Changing data requires seeing it: a role allowed to create, update or delete a class is also allowed to view it
  (with a warning).
* Unknown role names are ignored, with a warning: declare them in `roles`.

Example (the [clinic example](../examples/README.md#clinic-appointments)):

```
model Clinic Appointments   roles = "receptionist, doctor"
                            create_roles = "receptionist"     update_roles = "receptionist"
class Prescription          view_roles = "doctor"   create_roles = "doctor"   update_roles = "doctor"
class Doctor, Specialty     create_roles = ""       update_roles = ""         (only admin)
```

| Model | View | Create | Update | Delete |
| --- | --- | --- | --- | --- |
| Patient, Room, Medication, Appointment | admin, receptionist, doctor | admin, receptionist | admin, receptionist | admin |
| Doctor, Specialty | admin, receptionist, doctor | admin | admin | admin |
| Prescription | admin, doctor | admin, doctor | admin, doctor | admin |

The README of every generated application lists these permissions, and the warnings are printed while generating.

### Where to put the tagged values

Class tags are set like any other tag (see [mapping.md](mapping.md#classes) and [usage.md](usage.md#modelling-tips)). Model tags:

| Tool | How |
| --- | --- |
| Eclipse Papyrus (and other XMI tools with profiles) | Add a stereotype extending `Package` (or `Model`) to your profile, with `roles`, `view_roles`... as attributes, and apply it to the model. Any stereotype name works |
| Enterprise Architect | Tagged values of the package that contains the model (the package exported as XMI) |
| Visual Paradigm XML | Not supported: use the class tags (with the default roles) or an XMI export |
| Markdown with Mermaid | `roles`, `view_roles`... in the `yaml uml2fmw` block after the diagram (see [usage.md](usage.md#markdown-with-mermaid-class-diagrams)); the class tags go under `classes` |

## What is generated

| | Django | FastAPI + React | Spring Boot + React | Pyramid |
| --- | --- | --- | --- | --- |
| Sign in | Django's login page (`/accounts/login/`) | `/api/auth/login` and a React sign-in page | same API and React pages as FastAPI | `/login` page |
| Sessions | Django sessions (database), 8 hours | server-side sessions (database, hashed tokens), 8 hours or 60 minutes idle | servlet sessions (memory), 8 hours or 60 minutes idle | signed cookie, 8 hours |
| Roles | Django groups, permissions synchronized after `migrate` | `auth_user_role` table, checked by every endpoint | checked by URL rules and every endpoint | security policy with `<class>:<action>` permissions |
| Users | admin site | `/api/users` + *Users* pages (admin) | same as FastAPI | `<package>_users` command |
| First admin | `createsuperuser` or `ensure_admin` (env) | `python -m app.manage create-admin` or `ensure-admin` (env) | `ADMIN_USERNAME`/`ADMIN_PASSWORD` at startup | `initialize_<package>_db` (env) |
| Passwords | Argon2; Django validators, 10+ characters | Argon2; 10+ characters, not common/numeric/username | bcrypt; same rules as FastAPI | Argon2; 10+ characters |
| Sign-in throttling | django-axes: account locked 15 min after 5 failures | account locked 15 min after 5 failures, address after 50 | same as FastAPI | account locked 15 min after 5 failures |
| CSRF | Django CSRF | token per session, `X-CSRF-Token` header | same as FastAPI | Pyramid CSRF tokens in forms |
| Audit log | changes and sign-ins; admin site (read-only) | changes and sign-ins; `/api/audit` + *Audit log* page | same as FastAPI | sign-ins and sign-outs (table) |
| Headers | CSP, HSTS (with `DJANGO_HTTPS`), X-Frame-Options, nosniff, Referrer-Policy, COOP | CSP, HSTS (production), X-Frame-Options, nosniff, Referrer-Policy, Permissions-Policy | same as FastAPI | same, but CSP allows inline scripts (deform) |
| CI (GitHub Actions) | tests, `check --deploy`, migrations, pip-audit | tests, migrations, frontend build, pip-audit, npm audit | `mvn verify`, frontend build, OWASP dependency-check, npm audit | tests, pip-audit |

Details common to all of them:

* Pages and buttons the user may not use are hidden, and the server refuses the requests anyway (403).
* Sessions end on sign-out, and the user's other sessions end when the password changes; a new session is
  created at sign-in (no session fixation). Cookies are `HttpOnly`, `SameSite=Lax`, and `Secure` in production.
* Failed sign-ins give the same message whether the user exists or not, and take the same time.
* The audit log records who did what and when, with the changed values (passwords never). In the APIs, the user
  interface also shows it to administrators.
* In the APIs, the last active administrator can't be deleted, deactivated or lose the `admin` role.

### The API (FastAPI and Spring Boot)

Both APIs have the same contract, so the React interface works with either:

| Endpoint | Description |
| --- | --- |
| `POST /api/auth/login` | `{"username", "password"}`: sets the session cookie, returns the user and a CSRF token |
| `GET /api/auth/me` | Current user, roles, permissions (`{"book": ["view", "create"]...}`) and CSRF token |
| `POST /api/auth/logout` | Sign out |
| `POST /api/auth/password` | `{"current_password", "new_password"}` |
| `/api/users`, `/api/users/<id>` | Users (admin) |
| `GET /api/roles` | Roles and descriptions |
| `GET /api/audit` | Audit log (admin), newest first; `entity` and `username` filters |

Requests that change data (`POST`, `PATCH`, `DELETE`) send the CSRF token in the `X-CSRF-Token` header; a
missing or wrong token gives 403. Not signed in gives 401 (the React interface then shows the sign-in page and
comes back afterwards).

## Before going to production

* Serve the application **over HTTPS only** (a reverse proxy or the hosting platform), and keep the production
  settings: `DJANGO_DEBUG=false` and `DJANGO_HTTPS=true`; `APP_ENV=production` (FastAPI, Spring Boot);
  `production.ini` (Pyramid). They make cookies `Secure` and turn on HSTS.
* Set the secrets from a secret store, never in the repository: `DJANGO_SECRET_KEY`, `SESSION_SECRET` (Pyramid),
  `ADMIN_PASSWORD` (only needed for the first start), database passwords.
* Review the roles table of the generated `README.md`; adjust the tags in the model (or the generated
  `roles.py`/`permissions.py`/`Permissions.java`).
* Keep the dependencies up to date: the CI workflow fails on known vulnerabilities.
* Back up the database, including the audit log table (`audit_log`; `audit_auditentry` in Django), and decide
  how long to keep it.
* Run `python manage.py check --deploy` (Django).

## Extending

Not generated, but easy to add to the generated code:

* **Two-factor authentication.** Django: [django-otp](https://django-otp-official.readthedocs.io/) or
  [django-allauth](https://docs.allauth.org/) (MFA). FastAPI: add a TOTP secret to `UserAccount` (e.g. with
  [pyotp](https://pyauth.github.io/pyotp/)) and a second step to `/api/auth/login`. Spring Boot: Spring Security's
  one-time-token and multi-factor support, or a TOTP step in `AuthController`.
* **Single sign-on** (OpenID Connect, SAML): Django with mozilla-django-oidc or allauth; FastAPI with Authlib;
  Spring Boot with `spring-boot-starter-oauth2-client`. Map the identity provider's groups to the generated roles.
* **Row-level rules** (e.g. "doctors only see their own appointments"): filter the querysets (Django), the
  queries in `crud.py`/the routers (FastAPI) or the repositories (Spring Boot).
* **Several Spring Boot instances**: store the sessions in the database with Spring Session JDBC.
* **Password reset by e-mail**: Django's `PasswordResetView`; in the APIs, a token table and an e-mail sender.
