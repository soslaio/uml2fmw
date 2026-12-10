# Deploying generated applications

The Django, FastAPI + React and Spring Boot + React applications come ready for production: sign-in and
role-based permissions, settings from environment variables, PostgreSQL support, a production web server
(Gunicorn / Uvicorn / embedded Tomcat), a `Dockerfile`, a `docker-compose.yml` and a GitHub Actions workflow. This
guide covers three ways of running them:

1. [Docker Compose on a server](#1-docker-compose-on-a-server): the simplest complete setup.
2. [A hosting platform that runs containers](#2-hosting-platforms) (Render, Railway, Fly.io, Google Cloud Run...).
3. [A Linux server without Docker](#3-linux-server-without-docker) (systemd + Nginx).

The commands use `<package>` for the name of the generated folder (e.g. `library`) and `example.com` for your
domain.

## Before deploying

Go through this list whatever the method (see also [security.md](security.md#before-going-to-production)):

- [ ] **Roles and permissions.** Check the table in the generated `README.md`: it comes from the tagged values of
  the UML model (see [security.md](security.md)).
- [ ] **First administrator.** Set `ADMIN_USERNAME` and `ADMIN_PASSWORD` (a long, unique password) for the first
  start: the Docker images create that administrator when the database has none. Other users are created by the
  administrators (Django admin site, *Users* page of the React interface, `<package>_users` command for Pyramid).
- [ ] **Migrations are committed.** Django: `python manage.py makemigrations <package>`. FastAPI:
  `alembic revision --autogenerate -m "initial"` in `backend/`. Spring Boot: the Flyway migrations are generated
  (`backend/src/main/resources/db/migration/`). The containers apply them when they start.
- [ ] **Secrets.** A long random `DJANGO_SECRET_KEY` (Django; required when `DJANGO_DEBUG` is false) or
  `SESSION_SECRET` (Pyramid), a strong database password and the administrator password, kept out of version
  control (`.env` is in `.gitignore`). Generate a key with
  `python -c "import secrets; print(secrets.token_urlsafe(50))"`.
- [ ] **Production mode.** Django: `DJANGO_DEBUG=false`. FastAPI and Spring Boot: `APP_ENV=production`. Pyramid:
  `production.ini`. The `docker-compose.yml` files and Docker images already set them.
- [ ] **Host names.** Django: `DJANGO_ALLOWED_HOSTS=example.com` and, with HTTPS,
  `DJANGO_CSRF_TRUSTED_ORIGINS=https://example.com`.
- [ ] **HTTPS** in front of the application (a reverse proxy or the platform's load balancer). The session
  cookies are `Secure` in production, so **signing in doesn't work over plain HTTP** (except on `localhost`); to try
  a production setup without HTTPS, set `COOKIE_SECURE=false` temporarily. Django: set `DJANGO_HTTPS=true` when a
  proxy terminates HTTPS (it also turns on HSTS).
- [ ] **PostgreSQL** rather than SQLite/H2 for anything with more than one user (`DATABASE_URL`).
- [ ] **Backups** of the database (it includes the users and the audit log).
- [ ] **Continuous integration.** Push the application to GitHub to run `.github/workflows/ci.yml`: tests,
  migration checks and dependency audits (pip-audit, npm audit, OWASP dependency-check). For the OWASP check, add an
  `NVD_API_KEY` secret to the repository (free key from the NVD) to make it faster.
- [ ] Django: `python manage.py check --deploy --fail-level WARNING` with the production settings (also run by
  the CI workflow).

## Environment variables

| Variable | Django | FastAPI | Spring Boot | Description |
| --- | --- | --- | --- | --- |
| `DATABASE_URL` | yes | yes | yes | `postgres://user:password@host:5432/name` (FastAPI also accepts `postgresql+psycopg://...`, Spring Boot `jdbc:...`). Default: a SQLite/H2 file; required in production for FastAPI and Spring Boot |
| `ADMIN_USERNAME`, `ADMIN_PASSWORD` | yes | yes | yes | First administrator, created when there is none |
| `DJANGO_SECRET_KEY` | yes | | | Secret key (required when `DJANGO_DEBUG` is false) |
| `DJANGO_DEBUG` | yes | | | `false` in production |
| `DJANGO_ALLOWED_HOSTS` | yes | | | Comma separated host names |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | yes | | | Comma separated origins, e.g. `https://example.com` |
| `DJANGO_HTTPS` | yes | | | `true` behind a proxy that terminates HTTPS (secure cookies, HSTS, redirection) |
| `APP_ENV` | | yes | yes | `production`: secure cookies, HSTS, database required (set by the Docker images) |
| `COOKIE_SECURE` | | yes | yes | Session cookie only over HTTPS (default: in production) |
| `SESSION_HOURS` | `DJANGO_SESSION_HOURS` | yes | yes | Session duration (8 hours) |
| `CORS_ORIGINS` | | yes | | Only if the frontend is served from another domain |
| `PORT` | yes | yes | yes | Port of the container (default 8000) |
| `WEB_CONCURRENCY` | yes | yes | | Number of worker processes in the container (3 / 2) |

The framework guides list the other settings (lockout, idle timeout, request size...).

## 1. Docker Compose on a server

Requirements: a Linux server with [Docker Engine and the Compose plugin](https://docs.docker.com/engine/install/).

```bash
# On your machine: commit the generated application (with its migrations) and push it.
# On the server:
git clone <your repository> <package> && cd <package>
cp .env.example .env
nano .env                      # set the secrets and host names (see above)
docker compose up -d --build
```

`docker compose up` starts PostgreSQL (data kept in the `db-data` volume) and the application on port 8000 (`PORT`
in `.env`). Put a reverse proxy with HTTPS in front of it (see [Nginx](#nginx-and-https) below, or use Caddy,
Traefik...).

Useful commands:

| Task | Command |
| --- | --- |
| Another administrator | Django: `docker compose exec web python manage.py createsuperuser`; FastAPI: `docker compose exec web python -m app.manage create-admin <username>`; or from the user interface |
| Logs | `docker compose logs -f web` |
| Update after a `git pull` | `docker compose up -d --build` (migrations are applied on start) |
| Database backup | `docker compose exec -T db pg_dump -U <package> <package> > backup.sql` |
| Restore | `docker compose exec -T db psql -U <package> <package> < backup.sql` |
| Shell | `docker compose exec web sh` |

Files uploaded through Django `FileField`/`ImageField` fields are stored in `/app/media` inside the container: add
a volume for it (`volumes: [media:/app/media]` in the `web` service) or use an object storage such as S3 with
`django-storages`, and serve them with the reverse proxy.

## 2. Hosting platforms

Platforms that build and run a `Dockerfile` (Render, Railway, Fly.io, Google Cloud Run, Azure Container Apps,
DigitalOcean App Platform, Heroku container stack...) all follow the same steps:

1. Create a PostgreSQL database on the platform and copy its connection URL.
2. Create a service from your repository, using the `Dockerfile` at the root of the generated application.
3. Set the environment variables: `DATABASE_URL`, `ADMIN_USERNAME`, `ADMIN_PASSWORD` and, for Django,
   `DJANGO_SECRET_KEY`, `DJANGO_DEBUG=false`, `DJANGO_ALLOWED_HOSTS=<the platform's host name>`,
   `DJANGO_CSRF_TRUSTED_ORIGINS=https://<host name>` and `DJANGO_HTTPS=true`. Use the platform's secret storage
   for the passwords and keys.
4. Deploy. The container listens on `$PORT` when the platform sets it (8000 otherwise), applies the migrations and
   creates the administrator (if there is none) when it starts. The platforms serve the site over HTTPS, which the
   secure session cookies need.

When running several instances, apply the migrations once per release instead (most platforms have a "release" or
"pre-deploy" command: `python manage.py migrate` / `alembic upgrade head`) and remove them from the `CMD` of the
`Dockerfile` (Spring Boot: Flyway handles concurrent starts with a lock, but the sessions are kept in memory, so
add Spring Session JDBC or sticky sessions). The container file system is usually ephemeral: keep uploaded files in
an object storage.

## 3. Linux server without Docker

Example for Ubuntu/Debian. Install the system packages:

```bash
sudo apt install python3 python3-venv postgresql nginx
sudo apt install nodejs npm        # React frontends only, to build them (Node.js 20.19+ or 22.12+)
sudo apt install openjdk-21-jdk    # Spring Boot only
```

Create the database and a user for the application:

```bash
sudo -u postgres createuser --pwprompt <package>
sudo -u postgres createdb --owner <package> <package>
sudo useradd --system --create-home --home-dir /srv/<package> app
sudo -u app git clone <your repository> /srv/<package>/code
```

Create `/srv/<package>/code/.env` from `.env.example` with the production values, including
`DATABASE_URL=postgres://<package>:<password>@localhost:5432/<package>`, `ADMIN_USERNAME`/`ADMIN_PASSWORD` and,
for FastAPI and Spring Boot, `APP_ENV=production`. Make it readable only by the application
(`sudo chown app: .env && sudo chmod 600 .env`).

### Django

```bash
cd /srv/<package>/code
sudo -u app python3 -m venv .venv
sudo -u app .venv/bin/pip install -r requirements.txt
sudo -u app sh -c 'set -a; . ./.env; .venv/bin/python manage.py migrate && .venv/bin/python manage.py collectstatic --noinput'
sudo -u app sh -c 'set -a; . ./.env; .venv/bin/python manage.py ensure_admin'
```

`/etc/systemd/system/<package>.service`:

```ini
[Unit]
Description=<package> (Django)
After=network.target postgresql.service

[Service]
User=app
WorkingDirectory=/srv/<package>/code
EnvironmentFile=/srv/<package>/code/.env
ExecStart=/srv/<package>/code/.venv/bin/gunicorn config.wsgi:application --bind 127.0.0.1:8000 --workers 3 --access-logfile -
Restart=always

[Install]
WantedBy=multi-user.target
```

Static files are served by the application (WhiteNoise), so Nginx only needs to forward the requests.

### FastAPI + React

```bash
cd /srv/<package>/code
sudo -u app sh -c 'cd frontend && npm ci && npm run build'     # or build elsewhere and copy frontend/dist
sudo -u app python3 -m venv backend/.venv
sudo -u app backend/.venv/bin/pip install -r backend/requirements.txt
sudo -u app sh -c 'set -a; . ./.env; cd backend && .venv/bin/alembic upgrade head && .venv/bin/python -m app.manage ensure-admin'
```

`/etc/systemd/system/<package>.service`:

```ini
[Unit]
Description=<package> (FastAPI)
After=network.target postgresql.service

[Service]
User=app
WorkingDirectory=/srv/<package>/code/backend
EnvironmentFile=/srv/<package>/code/.env
ExecStart=/srv/<package>/code/backend/.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 2 --proxy-headers
Restart=always

[Install]
WantedBy=multi-user.target
```

The API serves the built frontend (`frontend/dist`) at `/`, so, as with Django, Nginx only forwards the requests.
(Without `npm` on the server, run `npm ci && npm run build` in your CI or on your machine and copy `frontend/dist`.)

### Spring Boot + React

```bash
cd /srv/<package>/code
sudo -u app sh -c 'cd frontend && npm ci && npm run build'
sudo -u app sh -c 'cd backend && ./mvnw -B package -DskipTests'    # or build target/app.jar in your CI
```

`/etc/systemd/system/<package>.service`:

```ini
[Unit]
Description=<package> (Spring Boot)
After=network.target postgresql.service

[Service]
User=app
WorkingDirectory=/srv/<package>/code/backend
EnvironmentFile=/srv/<package>/code/.env
Environment=FRONTEND_DIST=/srv/<package>/code/frontend/dist
ExecStart=/usr/bin/java -XX:MaxRAMPercentage=75 -jar target/app.jar --server.address=127.0.0.1
Restart=always

[Install]
WantedBy=multi-user.target
```

Flyway applies the migrations and the administrator is created when the application starts.

### Start the service

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now <package>
sudo systemctl status <package>
journalctl -u <package> -f          # logs
```

### Nginx and HTTPS

`/etc/nginx/sites-available/<package>`:

```nginx
server {
    listen 80;
    server_name example.com;
    client_max_body_size 20m;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

```bash
sudo ln -s /etc/nginx/sites-available/<package> /etc/nginx/sites-enabled/
sudo nginx -t && sudo systemctl reload nginx
sudo apt install certbot python3-certbot-nginx
sudo certbot --nginx -d example.com          # HTTPS certificate from Let's Encrypt, renewed automatically
```

The same Nginx configuration works in front of the Docker Compose setup (option 1).

### Updating

```bash
cd /srv/<package>/code && sudo -u app git pull
# Django:
sudo -u app .venv/bin/pip install -r requirements.txt
sudo -u app sh -c 'set -a; . ./.env; .venv/bin/python manage.py migrate && .venv/bin/python manage.py collectstatic --noinput'
# FastAPI + React:
sudo -u app sh -c 'cd frontend && npm ci && npm run build'
sudo -u app backend/.venv/bin/pip install -r backend/requirements.txt
sudo -u app sh -c 'set -a; . ./.env; cd backend && .venv/bin/alembic upgrade head'
# Spring Boot + React:
sudo -u app sh -c 'cd frontend && npm ci && npm run build'
sudo -u app sh -c 'cd backend && ./mvnw -B package -DskipTests'
# All:
sudo systemctl restart <package>
```

## Pyramid

The Pyramid scaffold is legacy (it targets Pyramid 2, with the layout of the old `alchemy` scaffold) and has no
deployment files. Its `production.ini` runs the application with Waitress on port 6543, uses SQLite
(`sqlalchemy.url`), reads the session secret from `SESSION_SECRET` and only sends the session cookie over HTTPS:

```bash
pip install -e .
ADMIN_USERNAME=admin ADMIN_PASSWORD='...' initialize_<package>_db production.ini
SESSION_SECRET='<long random value>' pserve production.ini
```

For a real deployment, change `sqlalchemy.url` to a PostgreSQL URL (and install `psycopg`), run `pserve` under
systemd as in [option 3](#3-linux-server-without-docker) (with `SESSION_SECRET` in the `.env` file) and put Nginx
with HTTPS in front of it. Users are managed with `<package>_users production.ini ...`.
