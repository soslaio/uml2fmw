"""Settings, read from environment variables."""

import os
from pathlib import Path

#: Folder of the backend (the one containing the 'app' package).
BASE_DIR = Path(__file__).resolve().parent.parent


def _flag(name, default):
    return os.environ.get(name, str(default)).strip().lower() in ('1', 'true', 'yes', 'on')


def _int(name, default):
    return int(os.environ.get(name, default))


#: 'production' enables secure cookies, HSTS and requires the settings that have no safe default.
APP_ENV = os.environ.get('APP_ENV', 'development').strip().lower()
PRODUCTION = APP_ENV == 'production'


def _database_url():
    url = os.environ.get('DATABASE_URL')
    if not url:
        if PRODUCTION:
            raise RuntimeError('DATABASE_URL must be set when APP_ENV=production.')
        url = 'sqlite:///' + (BASE_DIR / 'app.db').as_posix()
    return normalize_url(url)


def normalize_url(url):
    """Hosting platforms often provide 'postgres://' URLs; SQLAlchemy needs the driver name."""
    for prefix in ('postgres://', 'postgresql://'):
        if url.startswith(prefix):
            return 'postgresql+psycopg://' + url[len(prefix):]
    return url


#: Database, e.g. 'sqlite:///app.db' or 'postgresql+psycopg://user:password@host:5432/name'.
DATABASE_URL = _database_url()
#: Log the SQL statements.
SQL_ECHO = _flag('SQL_ECHO', False)
#: Origins allowed to call the API from other domains (comma separated). Not needed when the
#: frontend is served by this application or through the development proxy.
CORS_ORIGINS = [origin for origin in os.environ.get('CORS_ORIGINS', '').split(',') if origin]
#: Folder of the built frontend ('npm run build'), served at the root of the site when it exists.
FRONTEND_DIST = Path(os.environ.get('FRONTEND_DIST', BASE_DIR.parent / 'frontend' / 'dist'))

# ------------------------------------------------------------------ security
#: Session cookies only sent over HTTPS (default: in production).
COOKIE_SECURE = _flag('COOKIE_SECURE', PRODUCTION)
#: A session ends after this many hours, or after this many minutes without requests.
SESSION_HOURS = _int('SESSION_HOURS', 8)
SESSION_IDLE_MINUTES = _int('SESSION_IDLE_MINUTES', 60)
#: Failed sign-ins before an account (or an address) is locked, and for how long.
LOGIN_MAX_FAILURES = _int('LOGIN_MAX_FAILURES', 5)
LOGIN_MAX_FAILURES_PER_IP = _int('LOGIN_MAX_FAILURES_PER_IP', 50)
LOGIN_LOCK_MINUTES = _int('LOGIN_LOCK_MINUTES', 15)
#: Largest accepted request body.
MAX_REQUEST_BYTES = _int('MAX_REQUEST_BYTES', 1024 * 1024)
#: Interactive API documentation at /docs (default: not in production).
API_DOCS = _flag('API_DOCS', not PRODUCTION)
