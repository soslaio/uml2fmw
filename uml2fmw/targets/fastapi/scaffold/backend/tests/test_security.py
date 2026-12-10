"""Access control and security features of the generated API."""

import datetime

import pytest
import sqlalchemy as sa

from app import config
from app.security import permissions
from app.security.models import UserSession

from .conftest import PASSWORD
from .spec import MODELS, Factory, missing_pk

ROLES = [name for name, _, _ in permissions.ROLES]


# ----------------------------------------------------------- authentication
@pytest.mark.parametrize('endpoint', sorted(MODELS))
def test_anonymous_requests_are_rejected(client, endpoint):
    assert client.get('/api/%s' % endpoint).status_code == 401
    assert client.post('/api/%s' % endpoint, json={}).status_code == 401
    assert client.delete('/api/%s/%s' % (endpoint, missing_pk(endpoint))).status_code == 401


def test_admin_endpoints_reject_anonymous_requests(client):
    for path in ('/api/users', '/api/audit', '/api/roles', '/api/auth/me'):
        assert client.get(path).status_code == 401


def test_sign_in_and_out(client, create_user):
    create_user('ana', ['editor'])
    response = client.post('/api/auth/login', json={'username': 'ana', 'password': PASSWORD})
    assert response.status_code == 200
    assert 'httponly' in response.headers['set-cookie'].lower()
    assert 'samesite=lax' in response.headers['set-cookie'].lower()
    csrf = response.json()['csrf_token']
    me = client.get('/api/auth/me').json()
    assert (me['username'], me['roles'], me['is_admin']) == ('ana', ['editor'], False)
    assert set(me['permissions']) == set(MODELS)
    assert client.post('/api/auth/logout', headers={'X-CSRF-Token': csrf}).status_code == 204
    assert client.get('/api/auth/me').status_code == 401


def test_wrong_password_and_unknown_user_get_the_same_answer(client, create_user):
    create_user('ana')
    wrong = client.post('/api/auth/login', json={'username': 'ana', 'password': 'wrong password!'})
    unknown = client.post('/api/auth/login', json={'username': 'nobody', 'password': 'wrong password!'})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


def test_inactive_users_cannot_sign_in(client, create_user):
    create_user('old', ['admin'], is_active=False)
    assert client.post('/api/auth/login', json={'username': 'old', 'password': PASSWORD}).status_code == 401


def test_account_is_locked_after_repeated_failures(client, create_user):
    create_user('ana', ['viewer'])
    for _ in range(config.LOGIN_MAX_FAILURES):
        assert client.post('/api/auth/login', json={'username': 'ana', 'password': 'bad password'}).status_code == 401
    response = client.post('/api/auth/login', json={'username': 'ana', 'password': PASSWORD})
    assert response.status_code == 429
    assert client.get('/api/auth/me').status_code == 401


def test_csrf_token_is_required_to_change_data(admin):
    endpoint = sorted(MODELS)[0]
    token = admin.headers.pop('X-CSRF-Token')
    assert admin.post('/api/%s' % endpoint, json={}).status_code == 403
    assert admin.post('/api/%s' % endpoint, json={}, headers={'X-CSRF-Token': 'forged'}).status_code == 403
    assert admin.post('/api/%s' % endpoint, json={}, headers={'X-CSRF-Token': token}).status_code in (201, 422)


def test_expired_sessions_are_rejected(admin, session_factory):
    with session_factory() as db:
        db.execute(sa.update(UserSession).values(
            expires_at=datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(seconds=1)))
        db.commit()
    assert admin.get('/api/auth/me').status_code == 401


def test_idle_sessions_are_rejected(admin, session_factory):
    idle = datetime.timedelta(minutes=config.SESSION_IDLE_MINUTES + 1)
    with session_factory() as db:
        db.execute(sa.update(UserSession).values(last_seen=datetime.datetime.now(datetime.timezone.utc) - idle))
        db.commit()
    assert admin.get('/api/auth/me').status_code == 401


# ------------------------------------------------------------ authorization
@pytest.mark.parametrize('role', [r for r in ROLES if r != permissions.ADMIN])
@pytest.mark.parametrize('endpoint', sorted(MODELS))
def test_permissions_follow_the_roles(sign_in, role, endpoint):
    user = sign_in(role)
    allowed = permissions.PERMISSIONS[endpoint]
    url = '/api/%s/%s' % (endpoint, missing_pk(endpoint))

    def expect(action, response, ok_codes):
        if role in allowed[action]:
            assert response.status_code in ok_codes, (action, response.text)
        else:
            assert response.status_code == 403, (action, response.text)

    expect('view', user.get('/api/%s' % endpoint), (200,))
    expect('create', user.post('/api/%s' % endpoint, json={}), (201, 422))
    expect('update', user.patch(url, json={}), (404,))
    expect('delete', user.delete(url), (404,))


def test_users_without_roles_can_do_nothing(sign_in):
    user = sign_in()
    for endpoint in MODELS:
        assert user.get('/api/%s' % endpoint).status_code == 403


def test_permissions_are_sent_to_the_frontend(sign_in):
    for role in ROLES:
        me = sign_in(role).get('/api/auth/me').json()
        for endpoint, actions in me['permissions'].items():
            assert actions == [a for a in permissions.ACTIONS if permissions.can([role], endpoint, a)]


# ------------------------------------------------------------------- users
def test_only_admins_manage_users(sign_in, admin):
    for role in ROLES:
        if role != permissions.ADMIN:
            user = sign_in(role)
            assert user.get('/api/users').status_code == 403
            assert user.post('/api/users', json={}).status_code == 403
            assert user.get('/api/audit').status_code == 403
    assert admin.get('/api/users').status_code == 200


def test_admin_creates_and_updates_users(admin, new_client):
    response = admin.post('/api/users', json={'username': 'bob', 'password': 'short', 'roles': ['viewer']})
    assert response.status_code == 422
    response = admin.post('/api/users', json={'username': 'bob', 'password': 'a long enough secret',
                                              'roles': [ROLES[-1]], 'full_name': 'Bob'})
    assert response.status_code == 201, response.text
    bob = response.json()
    assert bob['roles'] == [ROLES[-1]] and 'password' not in bob and 'password_hash' not in bob
    duplicate = admin.post('/api/users', json={'username': 'bob', 'password': 'a long enough secret'})
    assert duplicate.status_code == 422
    assert admin.post('/api/users', json={'username': 'x', 'password': 'a long enough secret',
                                          'roles': ['superhero']}).status_code == 422

    client = new_client()
    assert client.post('/api/auth/login', json={'username': 'bob', 'password': 'a long enough secret'}).status_code \
        == 200
    # Deactivating a user ends its sessions.
    assert admin.patch('/api/users/%d' % bob['id'], json={'is_active': False}).status_code == 200
    assert client.get('/api/auth/me').status_code == 401


def test_the_last_administrator_is_protected(admin):
    me = admin.get('/api/auth/me').json()
    assert admin.delete('/api/users/%d' % me['id']).status_code == 409
    assert admin.patch('/api/users/%d' % me['id'], json={'roles': [ROLES[-1]]}).status_code == 422
    assert admin.patch('/api/users/%d' % me['id'], json={'is_active': False}).status_code == 422


def test_password_change(sign_in, new_client):
    user = sign_in(ROLES[-1], username='carol')
    other_session = new_client()
    other_session.post('/api/auth/login', json={'username': 'carol', 'password': PASSWORD})
    assert user.post('/api/auth/password', json={'current_password': 'wrong', 'new_password': 'x' * 12}) \
        .status_code == 422
    assert user.post('/api/auth/password', json={'current_password': PASSWORD, 'new_password': '123'}) \
        .status_code == 422
    assert user.post('/api/auth/password', json={'current_password': PASSWORD,
                                                 'new_password': 'another good secret'}).status_code == 204
    assert user.get('/api/auth/me').status_code == 200            # this session continues
    assert other_session.get('/api/auth/me').status_code == 401   # the others end


# --------------------------------------------------------------- audit log
def test_changes_are_audited(admin):
    endpoint = sorted(MODELS)[0]
    created = Factory(admin).create(endpoint)
    pk = str(created[MODELS[endpoint]['pk']])
    admin.delete('/api/%s/%s' % (endpoint, pk))
    entries = admin.get('/api/audit', params={'entity': endpoint}).json()['items']
    actions = [(e['action'], e['object_pk'], e['username']) for e in entries]
    assert ('create', pk, 'admin') in actions and ('delete', pk, 'admin') in actions
    logins = admin.get('/api/audit', params={'username': 'admin'}).json()['items']
    assert any(e['action'] == 'login' for e in logins)


def test_failed_sign_ins_are_audited(client, admin):
    client.post('/api/auth/login', json={'username': 'mallory', 'password': 'guess guess'})
    entries = admin.get('/api/audit', params={'username': 'mallory'}).json()['items']
    assert [e['action'] for e in entries] == ['login_failed']


# ------------------------------------------------------------------ headers
def test_security_headers(client):
    response = client.get('/api/health')
    headers = response.headers
    assert "script-src 'self'" in headers['content-security-policy']
    assert "frame-ancestors 'none'" in headers['content-security-policy']
    assert headers['x-content-type-options'] == 'nosniff'
    assert headers['x-frame-options'] == 'DENY'
    assert headers['cache-control'] == 'no-store'


def test_large_requests_are_rejected(client):
    body = 'x' * (config.MAX_REQUEST_BYTES + 1)
    response = client.post('/api/auth/login', content=body, headers={'Content-Type': 'application/json'})
    assert response.status_code == 413
