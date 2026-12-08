"""Authentication and authorization (Pyramid 2 security policy).

* Users sign in with a form; the session is a signed HttpOnly cookie holding the user id.
* Every view requires a signed-in user (default permission 'authenticated'); views of the models
  require '<class>:<action>' permissions, given to the roles in permissions.py.
* Forms must send the session's CSRF token.
"""

import datetime
import os
import secrets

from pyramid.exceptions import ConfigurationError
from pyramid.security import Allowed, Denied
from pyramid.session import SignedCookieSessionFactory
from pyramid.settings import asbool

from . import permissions
from .models.security import UserAccount

AUTHENTICATED = 'authenticated'

CSP = ("default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; "
       "img-src 'self' data:; font-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'self'; "
       "form-action 'self'; frame-ancestors 'none'")  # deform initializes some widgets with inline scripts


def utcnow():
    return datetime.datetime.now(datetime.timezone.utc)


class SecurityPolicy:
    def identity(self, request):
        user_id = request.session.get('user_id')
        if user_id is None:
            return None
        user = request.dbsession.get(UserAccount, user_id)
        if user is None or not user.is_active:
            return None
        signed_in = request.session.get('signed_in_at', 0)
        changed = user.password_changed_at
        if changed is not None:
            if changed.tzinfo is None:  # SQLite returns naive datetimes (UTC)
                changed = changed.replace(tzinfo=datetime.timezone.utc)
            if signed_in < changed.timestamp():
                return None  # the password changed after this session started
        return user

    def authenticated_userid(self, request):
        user = request.identity
        return user.id if user is not None else None

    def permits(self, request, context, permission):
        user = request.identity
        if user is None:
            return Denied('Not signed in.')
        if permission == AUTHENTICATED:
            return Allowed('Signed in.')
        resource, _, action = permission.partition(':')
        if permissions.can(user.roles, resource, action):
            return Allowed('Allowed by the roles.')
        return Denied('Not allowed by the roles.')

    def remember(self, request, userid, **kw):
        request.session.invalidate()  # new session: no session fixation
        request.session['user_id'] = userid
        request.session['signed_in_at'] = utcnow().timestamp()
        request.session.new_csrf_token()
        return []

    def forget(self, request, **kw):
        request.session.invalidate()
        return []


def security_headers_tween(handler, registry):
    production = asbool(registry.settings.get('session.secure', False))

    def tween(request):
        response = handler(request)
        headers = response.headers
        headers.setdefault('Content-Security-Policy', CSP)
        headers.setdefault('X-Content-Type-Options', 'nosniff')
        headers.setdefault('X-Frame-Options', 'DENY')
        headers.setdefault('Referrer-Policy', 'same-origin')
        headers.setdefault('Permissions-Policy', 'camera=(), microphone=(), geolocation=(), payment=()')
        if production:
            headers.setdefault('Strict-Transport-Security', 'max-age=31536000; includeSubDomains')
        return response
    return tween


def includeme(config):
    settings = config.get_settings()
    secret = settings.get('session.secret') or os.environ.get('SESSION_SECRET')
    if not secret:
        raise ConfigurationError('Set session.secret in the .ini file or the SESSION_SECRET environment variable.')
    hours = int(settings.get('session.hours', 8))
    config.set_session_factory(SignedCookieSessionFactory(
        secret, httponly=True, samesite='Lax', secure=asbool(settings.get('session.secure', False)),
        timeout=hours * 3600, reissue_time=600, hashalg='sha512'))
    config.set_security_policy(SecurityPolicy())
    config.set_default_csrf_options(require_csrf=True)
    config.set_default_permission(AUTHENTICATED)
    config.add_tween('.security.security_headers_tween')


def new_secret():
    return secrets.token_urlsafe(48)
