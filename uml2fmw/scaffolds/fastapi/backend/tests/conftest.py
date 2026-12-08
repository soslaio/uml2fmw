import os

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import config, database
from app.main import app
from app.security import passwords
from app.security.models import UserAccount, UserRole

PASSWORD = 'correct horse battery staple'


@pytest.fixture
def session_factory():
    """A new in-memory database for each test (or TEST_DATABASE_URL, e.g. PostgreSQL, emptied for each test)."""
    url = os.environ.get('TEST_DATABASE_URL')
    if url:
        engine = database.create_db_engine(config.normalize_url(url))
        database.Base.metadata.drop_all(engine)
    else:
        engine = database.create_db_engine('sqlite://', poolclass=StaticPool)
    database.Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def get_test_db():
        with factory() as session:
            yield session

    app.dependency_overrides[database.get_db] = get_test_db
    yield factory
    app.dependency_overrides.clear()
    engine.dispose()


@pytest.fixture
def new_client(session_factory):
    """Creates test clients (each one with its own cookies)."""
    clients = []

    def create():
        client = TestClient(app)
        client.__enter__()
        clients.append(client)
        return client

    yield create
    for client in clients:
        client.__exit__(None, None, None)


@pytest.fixture
def client(new_client):
    """A client that hasn't signed in."""
    return new_client()


@pytest.fixture
def create_user(session_factory):
    def create(username, roles=(), password=PASSWORD, is_active=True):
        with session_factory() as db:
            if db.scalar(sa.select(UserAccount).where(UserAccount.username == username)) is None:
                db.add(UserAccount(username=username, password_hash=passwords.hash_password(password),
                                   is_active=is_active, role_links=[UserRole(role=role) for role in roles]))
                db.commit()
    return create


@pytest.fixture
def sign_in(new_client, create_user):
    """sign_in('editor') -> a client signed in as a user with those roles (sending the CSRF token)."""
    def sign(*roles, username=None):
        username = username or '-'.join(roles) or 'no-roles'
        create_user(username, roles)
        client = new_client()
        response = client.post('/api/auth/login', json={'username': username, 'password': PASSWORD})
        assert response.status_code == 200, response.text
        client.headers['X-CSRF-Token'] = response.json()['csrf_token']
        return client
    return sign


@pytest.fixture
def admin(sign_in):
    return sign_in('admin')
