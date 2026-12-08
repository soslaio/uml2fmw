"""Endpoints of authentication (/api/auth), users and roles (/api/users, /api/roles) and audit log (/api/audit)."""

import re
import typing

import sqlalchemy as sa
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..database import get_db
from . import audit, auth, passwords, permissions
from .models import AuditLogEntry, LoginAttempt, UserAccount, UserRole, UserSession, utcnow

router = APIRouter(tags=['Authentication and users'])
USERNAME = re.compile(r'^[A-Za-z0-9_.@+-]{1,150}$')


def known_roles(roles):
    unknown = [role for role in roles if role not in permissions.ROLE_NAMES]
    if unknown:
        raise ValueError('Unknown roles: %s.' % ', '.join(unknown))
    return sorted(set(roles))


def validation_error(field, message):
    return HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                         detail=[{'type': 'value_error', 'loc': ['body', field], 'msg': message}])


def check_password(password, username, field='password'):
    problems = passwords.password_problems(password, username)
    if problems:
        raise validation_error(field, ' '.join(problems))


# ---------------------------------------------------------------- sign in/out
class Credentials(BaseModel):
    username: str = Field(max_length=150)
    password: str = Field(max_length=256)


class PasswordChange(BaseModel):
    current_password: str = Field(max_length=256)
    new_password: str = Field(max_length=256)


@router.post('/auth/login')
def login(data: Credentials, request: Request, response: Response, db: Session = Depends(get_db)):
    ip_address = audit.client_ip(request)
    auth.check_login_allowed(db, data.username, ip_address)
    user = db.scalar(sa.select(UserAccount).where(UserAccount.username == data.username))
    valid = passwords.verify_password(user.password_hash if user is not None else None, data.password)
    if not valid or not user.is_active:
        db.add(LoginAttempt(username=data.username[:150], ip_address=ip_address[:45], success=False))
        audit.record(db, 'login_failed', username=data.username[:150], request=request)
        db.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail='Invalid username or password.')
    if passwords.needs_rehash(user.password_hash):
        user.password_hash = passwords.hash_password(data.password)
    db.add(LoginAttempt(username=user.username, ip_address=ip_address[:45], success=True))
    user.last_login = utcnow()
    session = auth.start_session(db, user, response)
    audit.record(db, 'login', user=user, request=request)
    db.commit()
    auth.no_store(response)
    return auth.user_payload(user, session)


@router.post('/auth/logout', status_code=status.HTTP_204_NO_CONTENT)
def logout(request: Request, response: Response, session: UserSession = Depends(auth.current_session),
           db: Session = Depends(get_db)):
    audit.record(db, 'logout', user=session.user, request=request)
    auth.end_session(db, session, response)
    db.commit()
    response.status_code = status.HTTP_204_NO_CONTENT
    return None


@router.get('/auth/me')
def me(response: Response, session: UserSession = Depends(auth.current_session)):
    auth.no_store(response)
    return auth.user_payload(session.user, session)


@router.post('/auth/password', status_code=status.HTTP_204_NO_CONTENT)
def change_password(data: PasswordChange, request: Request, session: UserSession = Depends(auth.current_session),
                    db: Session = Depends(get_db)):
    user = session.user
    if not passwords.verify_password(user.password_hash, data.current_password):
        raise validation_error('current_password', 'The current password is not correct.')
    check_password(data.new_password, user.username, 'new_password')
    user.password_hash = passwords.hash_password(data.new_password)
    auth.end_user_sessions(db, user, keep=session)
    audit.record(db, 'password_change', user=user, entity='users', obj_pk=user.id, label=user.username,
                 request=request)
    db.commit()


# ---------------------------------------------------------------------- users
class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    full_name: str
    email: str
    roles: list[str]
    is_active: bool
    created_at: typing.Any
    last_login: typing.Any = None


class UserCreate(BaseModel):
    username: str = Field(max_length=150)
    full_name: str = Field(default='', max_length=150)
    email: str = Field(default='', max_length=254)
    roles: list[str] = Field(default_factory=list)
    is_active: bool = True
    password: str = Field(max_length=256)

    @field_validator('username')
    @classmethod
    def valid_username(cls, value):
        if not USERNAME.match(value):
            raise ValueError('Use letters, digits and the characters _ . @ + - only.')
        return value

    @field_validator('roles')
    @classmethod
    def valid_roles(cls, value):
        return known_roles(value)


class UserUpdate(BaseModel):
    full_name: typing.Optional[str] = Field(default=None, max_length=150)
    email: typing.Optional[str] = Field(default=None, max_length=254)
    roles: typing.Optional[list[str]] = None
    is_active: typing.Optional[bool] = None
    password: typing.Optional[str] = Field(default=None, max_length=256)

    @field_validator('roles')
    @classmethod
    def valid_roles(cls, value):
        return None if value is None else known_roles(value)


def _other_active_admins(db, user):
    return db.scalar(sa.select(sa.func.count()).select_from(UserAccount).join(UserRole).where(
        UserRole.role == permissions.ADMIN, UserAccount.is_active.is_(True), UserAccount.id != user.id))


def _get_user(db, user_id):
    user = db.get(UserAccount, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail='User %s not found.' % user_id)
    return user


@router.get('/users', response_model=dict)
def list_users(offset: int = Query(0, ge=0), limit: int = Query(25, ge=1, le=1000), db: Session = Depends(get_db),
               admin: UserAccount = Depends(auth.require_admin)):
    total = db.scalar(sa.select(sa.func.count()).select_from(UserAccount))
    users = db.scalars(sa.select(UserAccount).order_by(UserAccount.username).offset(offset).limit(limit)).all()
    return {'items': [UserRead.model_validate(u).model_dump(mode='json') for u in users], 'total': total}


@router.post('/users', response_model=UserRead, status_code=status.HTTP_201_CREATED)
def create_user(data: UserCreate, request: Request, db: Session = Depends(get_db),
                admin: UserAccount = Depends(auth.require_admin)):
    check_password(data.password, data.username)
    user = UserAccount(username=data.username, full_name=data.full_name, email=data.email, is_active=data.is_active,
                       password_hash=passwords.hash_password(data.password),
                       role_links=[UserRole(role=role) for role in data.roles])
    db.add(user)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise validation_error('username', 'This username is already used.')
    audit.record(db, 'create', user=admin, entity='users', obj_pk=user.id, label=user.username, request=request,
                 changes={'username': user.username, 'roles': data.roles, 'is_active': data.is_active})
    db.commit()
    db.refresh(user)
    return user


@router.get('/users/{user_id}', response_model=UserRead)
def get_user(user_id: int, db: Session = Depends(get_db), admin: UserAccount = Depends(auth.require_admin)):
    return _get_user(db, user_id)


@router.patch('/users/{user_id}', response_model=UserRead)
def update_user(user_id: int, data: UserUpdate, request: Request, db: Session = Depends(get_db),
                admin: UserAccount = Depends(auth.require_admin)):
    user = _get_user(db, user_id)
    values = data.model_dump(exclude_unset=True)
    changes = {}
    losing_admin = ('roles' in values and permissions.ADMIN not in (values['roles'] or [])) or \
        values.get('is_active') is False
    if losing_admin and permissions.ADMIN in user.roles and user.is_active and not _other_active_admins(db, user):
        raise validation_error('roles', 'There must be at least one active administrator.')
    for name in ('full_name', 'email', 'is_active'):
        if name in values and values[name] is not None and values[name] != getattr(user, name):
            changes[name] = [getattr(user, name), values[name]]
            setattr(user, name, values[name])
    if values.get('roles') is not None and sorted(values['roles']) != user.roles:
        changes['roles'] = [user.roles, sorted(values['roles'])]
        user.role_links = [UserRole(role=role) for role in sorted(values['roles'])]
    if values.get('password'):
        check_password(values['password'], user.username)
        user.password_hash = passwords.hash_password(values['password'])
        changes['password'] = 'changed'
    if 'password' in changes or values.get('is_active') is False:
        auth.end_user_sessions(db, user)
    if changes:
        audit.record(db, 'update', user=admin, entity='users', obj_pk=user.id, label=user.username,
                     changes=changes, request=request)
    db.commit()
    db.refresh(user)
    return user


@router.delete('/users/{user_id}', status_code=status.HTTP_204_NO_CONTENT)
def delete_user(user_id: int, request: Request, db: Session = Depends(get_db),
                admin: UserAccount = Depends(auth.require_admin)):
    user = _get_user(db, user_id)
    if user.id == admin.id:
        raise HTTPException(status.HTTP_409_CONFLICT, detail='You can\'t delete your own account.')
    if permissions.ADMIN in user.roles and user.is_active and not _other_active_admins(db, user):
        raise HTTPException(status.HTTP_409_CONFLICT, detail='There must be at least one active administrator.')
    audit.record(db, 'delete', user=admin, entity='users', obj_pk=user.id, label=user.username, request=request)
    db.delete(user)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get('/roles')
def list_roles(user: UserAccount = Depends(auth.current_user)):
    return [{'name': name, 'label': label, 'description': description}
            for name, label, description in permissions.ROLES]


# ------------------------------------------------------------------ audit log
@router.get('/audit')
def list_audit(offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=1000),
               entity: typing.Optional[str] = None, username: typing.Optional[str] = None,
               db: Session = Depends(get_db), admin: UserAccount = Depends(auth.require_admin)):
    query = sa.select(AuditLogEntry)
    if entity:
        query = query.where(AuditLogEntry.entity == entity)
    if username:
        query = query.where(AuditLogEntry.username == username)
    total = db.scalar(sa.select(sa.func.count()).select_from(query.subquery()))
    entries = db.scalars(query.order_by(AuditLogEntry.at.desc(), AuditLogEntry.id.desc())
                         .offset(offset).limit(limit)).all()
    items = [{'id': e.id, 'at': e.at, 'user_id': e.user_id, 'username': e.username, 'action': e.action,
              'entity': e.entity, 'object_pk': e.object_pk, 'object_label': e.object_label, 'changes': e.changes,
              'ip_address': e.ip_address} for e in entries]
    return {'items': items, 'total': total}
