"""Users, roles, sign-in attempts and audit log."""

import datetime

import sqlalchemy as sa
from sqlalchemy.orm import relationship

from .meta import Base


def utcnow():
    return datetime.datetime.now(datetime.timezone.utc)


class UserAccount(Base):
    __tablename__ = 'auth_user'
    id = sa.Column(sa.Integer, primary_key=True)
    username = sa.Column(sa.String(150), unique=True, nullable=False)
    full_name = sa.Column(sa.String(150), nullable=False, default='')
    password_hash = sa.Column(sa.String(255), nullable=False)
    is_active = sa.Column(sa.Boolean, nullable=False, default=True)
    password_changed_at = sa.Column(sa.DateTime(timezone=True))
    last_login = sa.Column(sa.DateTime(timezone=True))
    role_links = relationship('UserRole', cascade='all, delete-orphan', lazy='selectin',
                              info={'colanderalchemy': {'exclude': True}})

    @property
    def roles(self):
        return sorted(link.role for link in self.role_links)

    def __str__(self):
        return self.username


class UserRole(Base):
    __tablename__ = 'auth_user_role'
    user_id = sa.Column(sa.ForeignKey('auth_user.id', ondelete='CASCADE'), primary_key=True)
    role = sa.Column(sa.String(50), primary_key=True)


class LoginAttempt(Base):
    __tablename__ = 'auth_login_attempt'
    id = sa.Column(sa.Integer, primary_key=True)
    username = sa.Column(sa.String(150), nullable=False, index=True)
    ip_address = sa.Column(sa.String(45), nullable=False, default='')
    success = sa.Column(sa.Boolean, nullable=False)
    at = sa.Column(sa.DateTime(timezone=True), nullable=False, default=utcnow, index=True)


class AuditLogEntry(Base):
    __tablename__ = 'audit_log'
    id = sa.Column(sa.Integer, primary_key=True)
    at = sa.Column(sa.DateTime(timezone=True), nullable=False, default=utcnow, index=True)
    username = sa.Column(sa.String(150), nullable=False, default='')
    action = sa.Column(sa.String(30), nullable=False)
    ip_address = sa.Column(sa.String(45), nullable=False, default='')
