"""Access control of the generated application (run with: pytest)."""

import os
import re
import tempfile
import unittest

import sqlalchemy as sa
import transaction
from webtest import TestApp

from . import main, passwords
from .models import get_engine, get_session_factory, get_tm_session
from .models.meta import Base
from .models.security import UserAccount, UserRole, utcnow
from .permissions import ADMIN, ROLES, can
from .views.default import PAGES

PASSWORD = 'correct horse battery staple'


class SecurityTests(unittest.TestCase):

    def setUp(self):
        handle, self.database = tempfile.mkstemp(suffix='.sqlite')
        os.close(handle)
        settings = {'sqlalchemy.url': 'sqlite:///' + self.database, 'session.secret': 'test secret'}
        self.engine = get_engine(settings)
        Base.metadata.create_all(self.engine)
        self.app = TestApp(main({}, **settings))

    def tearDown(self):
        self.engine.dispose()
        os.remove(self.database)

    def add_user(self, username, *roles):
        with transaction.manager:
            db = get_tm_session(get_session_factory(self.engine), transaction.manager)
            db.add(UserAccount(username=username, password_hash=passwords.hash_password(PASSWORD),
                               role_links=[UserRole(role=role) for role in roles]))

    def sign_in(self, username, password=PASSWORD, status=302):
        form = self.app.get('/login').forms[0]
        form['username'] = username
        form['password'] = password
        return form.submit(status=status)

    def test_pages_require_signing_in(self):
        response = self.app.get('/', status=302)
        self.assertIn('/login?next=%2F', response.location)
        for name, _ in PAGES:
            self.assertIn('/login', self.app.get('/' + name, status=302).location)

    def test_forms_require_the_csrf_token(self):
        self.add_user('ana', ADMIN)
        self.app.post('/login', {'username': 'ana', 'password': PASSWORD}, status=400)

    def test_sign_in_and_out(self):
        self.add_user('ana', ADMIN)
        self.assertIn('Invalid username or password', self.sign_in('ana', 'wrong password', status=200).text)
        self.sign_in('ana')
        home = self.app.get('/')
        for name, title in PAGES:
            self.assertIn(title, home.text)
            page = self.app.get('/' + name)
            self.assertIn('name="csrf_token"', page.text)
        home.forms[0].submit(status=302)  # sign out
        self.app.get('/', status=302)

    def test_account_is_locked_after_repeated_failures(self):
        self.add_user('ana', ADMIN)
        for _ in range(5):
            self.sign_in('ana', 'wrong password', status=200)
        self.assertIn('Too many failed sign-in attempts', self.sign_in('ana', status=429).text)

    def test_roles_limit_the_pages(self):
        for role, _, _ in ROLES:
            self.app.reset()
            self.add_user('user-' + role, role)
            self.sign_in('user-' + role)
            for name, title in PAGES:
                expected = 200 if can([role], name, 'create') else 403
                self.assertEqual(self.app.get('/' + name, expect_errors=True).status_int, expected, (role, name))

    def test_password_change_ends_other_sessions(self):
        self.add_user('ana', ADMIN)
        self.sign_in('ana')
        self.app.get('/', status=200)
        with transaction.manager:
            db = get_tm_session(get_session_factory(self.engine), transaction.manager)
            user = db.scalar(sa.select(UserAccount).where(UserAccount.username == 'ana'))
            user.password_changed_at = utcnow()
        self.app.get('/', status=302)

    def test_security_headers(self):
        response = self.app.get('/login')
        self.assertIn("frame-ancestors 'none'", response.headers['Content-Security-Policy'])
        self.assertEqual(response.headers['X-Frame-Options'], 'DENY')
        self.assertTrue(re.search('HttpOnly', self.app.get('/login').headers.get('Set-Cookie', 'HttpOnly'), re.I))
