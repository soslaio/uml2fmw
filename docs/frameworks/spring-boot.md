# Spring Boot + React

```bash
uml2fmw model.xmi --framework spring                                  # API + React user interface
uml2fmw model.xmi --framework spring --frontend none                  # API only
uml2fmw model.xmi --framework spring --java-package org.acme.library  # default: com.example.<package>
```

Generates a Spring Boot 4 application in Java 21 (Spring Web MVC, Spring Data JPA, Bean Validation, Spring
Security, Flyway) in `backend/`, built with the Maven wrapper. Its REST API is the same as the
[FastAPI](fastapi-react.md) one (paths, JSON documents, errors, sign-in), so the same React + TypeScript user
interface is generated in `frontend/`. In production the application also serves the built frontend.

The mapping of UML elements to JPA entities is in [../mapping.md](../mapping.md#spring-boot-jpa--flyway); users,
roles and security measures in [../security.md](../security.md); deployment in
[../deployment.md](../deployment.md#spring-boot--react).

## Requirements

* Java 21+ (a JDK). Maven isn't needed: `./mvnw` downloads it.
* Node.js 20.19+ (or 22.12+) and npm, for the frontend.

## Running it

API (first terminal):

```bash
cd generated/<package>/backend
ADMIN_USERNAME=admin ADMIN_PASSWORD='a long unique password' ./mvnw spring-boot:run
```

The API listens on http://127.0.0.1:8000/api/. In development the data is kept in an H2 database file
(`backend/data/`); the first start creates the tables (Flyway) and the administrator. The tests run with
`./mvnw test` (in-memory H2).

User interface (second terminal):

```bash
cd generated/<package>/frontend
npm install
npm run dev          # http://localhost:5173, forwards /api to port 8000
```

## Layout

```
<package>/
  README.md                      how to run it, roles and permissions, settings
  Dockerfile, docker-compose.yml, .env.example
  .github/workflows/ci.yml       build and tests, frontend build, OWASP dependency-check, npm audit
  backend/
    pom.xml, mvnw, mvnw.cmd, .mvn/   Maven build (Spring Boot parent, Java 21)
    src/main/java/<java package>/
      Application.java           entry point; converts DATABASE_URL to a JDBC URL
      domain/                    JPA entities and enumerations
      repository/                Spring Data repositories
      dto/                       <Model>Dto: Create, Update and Read records (JSON documents)
      web/                       a REST controller per model
      api/                       shared code: pagination, object references, validation errors, health
      security/                  users, sign-in (AuthController), users API (UserController), Permissions
                                 (generated from the model), password rules, audit log, filters
      config/                    SecurityConfig (URL rules, CSRF, headers), WebConfig (serves the frontend)
    src/main/resources/
      application.properties     settings (environment variables)
      db/migration/h2/, db/migration/postgresql/   Flyway migrations (V1__initial_schema.sql)
    src/test/java/<java package>/
      ApiTests.java              round trip and permissions of every model
      SecurityTests.java         sign-in, sessions, CSRF, lockout, users, audit log, headers
  frontend/                      React user interface (as with FastAPI)
```

## API

The endpoints, documents and errors are those of the FastAPI target: see
[fastapi-react.md](fastapi-react.md#api) and the endpoints of [../security.md](../security.md#the-api-fastapi-and-spring-boot).
There is no interactive documentation page (add `springdoc-openapi` if you need one).

## Access control

Spring Security checks the permission of each request from `security/Permissions.java` (generated from the tagged
values of the UML model): `GET` needs `view`, `POST` `create`, `PATCH` `update` and `DELETE` `delete` on the model.
Sessions are `HttpSession`s identified by an `HttpOnly` cookie; requests that change data must send the session's
CSRF token in `X-CSRF-Token`. Passwords are hashed with bcrypt. The first administrator is created at startup from
`ADMIN_USERNAME` and `ADMIN_PASSWORD` when there is none; the other users are managed in the user interface
(*Users*) or through `/api/users`.

Sessions are kept in memory: they are lost when the application restarts, and several instances behind a load
balancer don't share them. To run several instances, add `spring-session-jdbc` (sessions in the database).

## Database and migrations

Flyway creates and updates the schema from `src/main/resources/db/migration/<database>/`, and Hibernate checks at
startup that the entities match it (`spring.jpa.hibernate.ddl-auto=validate`). The generated `V1__initial_schema.sql`
exists for H2 (development, tests) and PostgreSQL (production).

After changing the entities, add a new migration for each database (`V2__add_isbn_index.sql`...), never edit one
that was already applied. When the UML model changes, generate the application into a temporary folder and compare
its `V1__initial_schema.sql` with yours to write the `V2`.

## Settings

| Environment variable | Default | Description |
| --- | --- | --- |
| `DATABASE_URL` | H2 file `backend/data/app` | `postgres://user:password@host:5432/name` or a `jdbc:` URL; required with `APP_ENV=production` |
| `APP_ENV` | (none) | `production` in production (set in the Docker image) |
| `ADMIN_USERNAME`, `ADMIN_PASSWORD` | (none) | First administrator, created at startup when there is none |
| `COOKIE_SECURE` | `false` (`true` in the Docker image) | Session cookie only sent over HTTPS |
| `SESSION_HOURS`, `SESSION_IDLE_MINUTES` | `8`, `60` | Session duration, and inactivity that ends it |
| `LOGIN_MAX_FAILURES`, `LOGIN_MAX_FAILURES_PER_IP`, `LOGIN_LOCK_MINUTES` | `5`, `50`, `15` | Lock after failed sign-ins |
| `MAX_REQUEST_BYTES` | `1048576` | Largest accepted request body |
| `PORT` | `8000` | HTTP port |
| `FRONTEND_DIST` | `../frontend/dist` | Built frontend served at `/` |
| `TEST_DATABASE_URL`, `TEST_DATABASE_USERNAME`, `TEST_DATABASE_PASSWORD` | in-memory H2 | Database of the tests (`jdbc:postgresql://...` to test on PostgreSQL) |

Any Spring property can also be set, e.g. `--server.port=9000` or `SPRING_DATASOURCE_URL`.

## Customizing

* Business rules: in the controllers (`web/`) or in services you add; validation annotations in `dto/`.
* Access rules: change the tags in the UML model, or `security/Permissions.java`. Rules per object (e.g. "only
  the author can edit") go in the controllers or repositories.
* As with the other targets, generating again replaces the whole folder: keep the application in its own
  repository and merge the new generated code (see [django.md](django.md#customizing)).
