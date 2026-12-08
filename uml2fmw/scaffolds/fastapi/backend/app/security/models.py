"""Users, roles, sessions, sign-in attempts and audit log."""

import datetime
import typing

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..database import Base


def utcnow():
    return datetime.datetime.now(datetime.timezone.utc)


class UserAccount(Base):
    """A person who can sign in. Permissions come from the roles (see permissions.py)."""

    __tablename__ = 'auth_user'
    id: Mapped[int] = mapped_column(sa.Integer, primary_key=True)
    username: Mapped[str] = mapped_column(sa.String(150), unique=True)
    full_name: Mapped[str] = mapped_column(sa.String(150), default='')
    email: Mapped[str] = mapped_column(sa.String(254), default='')
    password_hash: Mapped[str] = mapped_column(sa.String(255))
    is_active: Mapped[bool] = mapped_column(sa.Boolean, default=True)
    created_at: Mapped[datetime.datetime] = mapped_column(sa.DateTime(timezone=True), default=utcnow)
    last_login: Mapped[typing.Optional[datetime.datetime]] = mapped_column(sa.DateTime(timezone=True))
    role_links: Mapped[list['UserRole']] = relationship(cascade='all, delete-orphan', lazy='selectin')

    @property
    def roles(self):
        return sorted(link.role for link in self.role_links)

    def __str__(self):
        return self.username


class UserRole(Base):
    __tablename__ = 'auth_user_role'
    user_id: Mapped[int] = mapped_column(sa.ForeignKey('auth_user.id', ondelete='CASCADE'), primary_key=True)
    role: Mapped[str] = mapped_column(sa.String(50), primary_key=True)


class UserSession(Base):
    """A signed-in browser. The cookie holds a random token; only its SHA-256 hash is stored."""

    __tablename__ = 'auth_session'
    token_hash: Mapped[str] = mapped_column(sa.String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(sa.ForeignKey('auth_user.id', ondelete='CASCADE'), index=True)
    csrf_token: Mapped[str] = mapped_column(sa.String(64))
    created_at: Mapped[datetime.datetime] = mapped_column(sa.DateTime(timezone=True), default=utcnow)
    last_seen: Mapped[datetime.datetime] = mapped_column(sa.DateTime(timezone=True), default=utcnow)
    expires_at: Mapped[datetime.datetime] = mapped_column(sa.DateTime(timezone=True))
    user: Mapped[UserAccount] = relationship(lazy='joined')


class LoginAttempt(Base):
    """Sign-in attempts, used to lock accounts (and addresses) after repeated failures."""

    __tablename__ = 'auth_login_attempt'
    id: Mapped[int] = mapped_column(sa.Integer, primary_key=True)
    username: Mapped[str] = mapped_column(sa.String(150), index=True)
    ip_address: Mapped[str] = mapped_column(sa.String(45), index=True)
    success: Mapped[bool] = mapped_column(sa.Boolean)
    at: Mapped[datetime.datetime] = mapped_column(sa.DateTime(timezone=True), default=utcnow, index=True)


class AuditLogEntry(Base):
    """Who did what: sign-ins and changes to the data."""

    __tablename__ = 'audit_log'
    id: Mapped[int] = mapped_column(sa.Integer, primary_key=True)
    at: Mapped[datetime.datetime] = mapped_column(sa.DateTime(timezone=True), default=utcnow, index=True)
    user_id: Mapped[typing.Optional[int]] = mapped_column(sa.Integer)
    username: Mapped[str] = mapped_column(sa.String(150), default='')
    action: Mapped[str] = mapped_column(sa.String(30), index=True)
    entity: Mapped[str] = mapped_column(sa.String(100), default='', index=True)
    object_pk: Mapped[str] = mapped_column(sa.String(100), default='')
    object_label: Mapped[str] = mapped_column(sa.String(255), default='')
    changes: Mapped[typing.Optional[typing.Any]] = mapped_column(sa.JSON)
    ip_address: Mapped[str] = mapped_column(sa.String(45), default='')
