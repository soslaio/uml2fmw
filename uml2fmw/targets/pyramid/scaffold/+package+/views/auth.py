"""Sign in, sign out and access denied pages."""

import datetime

import sqlalchemy as sa
from pyramid.httpexceptions import HTTPFound, HTTPTooManyRequests
from pyramid.security import NO_PERMISSION_REQUIRED, forget, remember
from pyramid.view import forbidden_view_config, view_config

from .. import passwords
from ..models.security import AuditLogEntry, LoginAttempt, UserAccount, utcnow

MAX_FAILURES = 5
LOCK_MINUTES = 15


def _safe_next(value):
    return value if value and value.startswith('/') and not value.startswith(('//', '/\\')) else '/'


def _locked(dbsession, username):
    since = utcnow() - datetime.timedelta(minutes=LOCK_MINUTES)
    last_success = dbsession.scalar(sa.select(sa.func.max(LoginAttempt.at)).where(
        LoginAttempt.username == username, LoginAttempt.success.is_(True)))
    if last_success is not None:
        if last_success.tzinfo is None:
            last_success = last_success.replace(tzinfo=datetime.timezone.utc)
        since = max(since, last_success)
    failures = dbsession.scalar(sa.select(sa.func.count()).select_from(LoginAttempt).where(
        LoginAttempt.username == username, LoginAttempt.success.is_(False), LoginAttempt.at > since))
    return failures >= MAX_FAILURES


@view_config(route_name='login', renderer='../templates/login.jinja2', permission=NO_PERMISSION_REQUIRED)
def login_view(request):
    next_url = _safe_next(request.params.get('next'))
    error = None
    if request.method == 'POST':
        username = request.POST.get('username', '')[:150]
        password = request.POST.get('password', '')
        ip_address = (request.client_addr or '')[:45]
        if _locked(request.dbsession, username):
            request.response.status = HTTPTooManyRequests.code
            return {'error': 'Too many failed sign-in attempts. Try again in %d minutes.' % LOCK_MINUTES,
                    'next': next_url, 'username': username}
        user = request.dbsession.scalar(sa.select(UserAccount).where(UserAccount.username == username))
        if passwords.verify_password(user.password_hash if user else None, password) and user.is_active:
            request.dbsession.add(LoginAttempt(username=username, ip_address=ip_address, success=True))
            request.dbsession.add(AuditLogEntry(username=username, action='login', ip_address=ip_address))
            user.last_login = utcnow()
            headers = remember(request, user.id)
            return HTTPFound(location=next_url, headers=headers)
        request.dbsession.add(LoginAttempt(username=username, ip_address=ip_address, success=False))
        request.dbsession.add(AuditLogEntry(username=username, action='login_failed', ip_address=ip_address))
        error = 'Invalid username or password.'
    return {'error': error, 'next': next_url, 'username': request.POST.get('username', '')}


@view_config(route_name='logout', request_method='POST', permission=NO_PERMISSION_REQUIRED)
def logout_view(request):
    user = request.identity
    if user is not None:
        request.dbsession.add(AuditLogEntry(username=user.username, action='logout',
                                            ip_address=(request.client_addr or '')[:45]))
    return HTTPFound(location=request.route_url('login'), headers=forget(request))


@forbidden_view_config(renderer='../templates/403.jinja2')
def forbidden_view(request):
    if request.identity is None:
        return HTTPFound(location=request.route_url('login', _query={'next': request.path_qs}))
    request.response.status = 403
    return {}
