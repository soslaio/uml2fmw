"""Sessions, current user, permissions and CSRF protection.

* Signing in creates a server-side session; the browser gets its random token in an HttpOnly,
  SameSite=Lax cookie (Secure, with the '__Host-' prefix, in production). JavaScript never sees it.
* Requests that change data must send the session's CSRF token in the X-CSRF-Token header
  (the frontend gets it from /api/auth/me).
* Permissions come from the roles of the user (permissions.py).
"""

import datetime
import hashlib
import hmac
import secrets

import sqlalchemy as sa
from fastapi import Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from .. import config
from ..database import get_db
from . import permissions
from .models import LoginAttempt, UserAccount, UserSession, utcnow

SAFE_METHODS = frozenset(['GET', 'HEAD', 'OPTIONS'])
COOKIE_NAME = '__Host-session' if config.COOKIE_SECURE else 'session'
CSRF_HEADER = 'X-CSRF-Token'


def _hash(token):
    return hashlib.sha256(token.encode('utf-8')).hexdigest()


def _aware(moment):
    """Datetimes read from SQLite are naive (UTC)."""
    return moment if moment.tzinfo is not None else moment.replace(tzinfo=datetime.timezone.utc)


# ------------------------------------------------------------------ sessions
def start_session(db, user, response):
    """Create a session for ``user`` and set its cookie. Returns the session."""
    token = secrets.token_urlsafe(32)
    now = utcnow()
    session = UserSession(token_hash=_hash(token), user_id=user.id, csrf_token=secrets.token_urlsafe(32),
                          created_at=now, last_seen=now,
                          expires_at=now + datetime.timedelta(hours=config.SESSION_HOURS))
    db.add(session)
    response.set_cookie(COOKIE_NAME, token, max_age=config.SESSION_HOURS * 3600, path='/', httponly=True,
                        secure=config.COOKIE_SECURE, samesite='lax')
    return session


def end_session(db, session, response):
    db.delete(session)
    response.delete_cookie(COOKIE_NAME, path='/', httponly=True, secure=config.COOKIE_SECURE, samesite='lax')


def end_user_sessions(db, user, keep=None):
    """Sign a user out everywhere (e.g. after a password change or deactivation)."""
    query = sa.delete(UserSession).where(UserSession.user_id == user.id)
    if keep is not None:
        query = query.where(UserSession.token_hash != keep.token_hash)
    db.execute(query)


def current_session(request: Request, db: Session = Depends(get_db)):
    """The valid session of the request (401 otherwise). Checks the CSRF token of unsafe requests."""
    token = request.cookies.get(COOKIE_NAME)
    session = db.get(UserSession, _hash(token)) if token else None
    now = utcnow()
    if session is not None:
        idle = now - _aware(session.last_seen) > datetime.timedelta(minutes=config.SESSION_IDLE_MINUTES)
        if _aware(session.expires_at) <= now or idle or not session.user.is_active:
            db.delete(session)
            db.commit()
            session = None
    if session is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail='Authentication required.')
    if request.method not in SAFE_METHODS:
        sent = request.headers.get(CSRF_HEADER, '')
        if not hmac.compare_digest(sent.encode('utf-8'), session.csrf_token.encode('utf-8')):
            raise HTTPException(status.HTTP_403_FORBIDDEN, detail='Missing or invalid CSRF token.')
    if now - _aware(session.last_seen) > datetime.timedelta(minutes=1):
        session.last_seen = now
        db.commit()
    request.state.user = session.user
    return session


def current_user(session: UserSession = Depends(current_session)):
    return session.user


def require(resource, action):
    """Dependency: the current user, who must be allowed to do ``action`` on ``resource``."""
    def dependency(user: UserAccount = Depends(current_user)):
        if not permissions.can(user.roles, resource, action):
            raise HTTPException(status.HTTP_403_FORBIDDEN,
                                detail='You don\'t have permission to %s %s.' % (action, resource))
        return user
    return dependency


def require_admin(user: UserAccount = Depends(current_user)):
    if permissions.ADMIN not in user.roles:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail='Only administrators can do this.')
    return user


# ------------------------------------------------------------- sign-in limits
def check_login_allowed(db, username, ip_address):
    """429 when the account or the address had too many recent failures."""
    since = utcnow() - datetime.timedelta(minutes=config.LOGIN_LOCK_MINUTES)
    last_success = db.scalar(sa.select(sa.func.max(LoginAttempt.at)).where(
        LoginAttempt.username == username, LoginAttempt.success.is_(True)))
    if last_success is not None and _aware(last_success) > since:
        since = _aware(last_success)
    account_failures = db.scalar(sa.select(sa.func.count()).select_from(LoginAttempt).where(
        LoginAttempt.username == username, LoginAttempt.success.is_(False), LoginAttempt.at > since))
    address_failures = db.scalar(sa.select(sa.func.count()).select_from(LoginAttempt).where(
        LoginAttempt.ip_address == ip_address, LoginAttempt.success.is_(False),
        LoginAttempt.at > utcnow() - datetime.timedelta(minutes=config.LOGIN_LOCK_MINUTES)))
    if account_failures >= config.LOGIN_MAX_FAILURES or address_failures >= config.LOGIN_MAX_FAILURES_PER_IP:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS,
                            detail='Too many failed sign-in attempts. Try again in %d minutes.'
                                   % config.LOGIN_LOCK_MINUTES)


def user_payload(user, session=None):
    """What the frontend knows about the signed-in user."""
    payload = {'id': user.id, 'username': user.username, 'full_name': user.full_name, 'email': user.email,
               'roles': user.roles, 'is_admin': permissions.ADMIN in user.roles,
               'permissions': permissions.allowed_actions(user.roles)}
    if session is not None:
        payload['csrf_token'] = session.csrf_token
    return payload


def no_store(response: Response):
    response.headers['Cache-Control'] = 'no-store'
