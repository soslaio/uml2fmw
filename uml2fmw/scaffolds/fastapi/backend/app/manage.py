"""Administration commands.

    python -m app.manage create-admin USERNAME      # asks for the password
    python -m app.manage ensure-admin               # from ADMIN_USERNAME / ADMIN_PASSWORD, if there's no admin yet
"""

import argparse
import getpass
import os
import sys

import sqlalchemy as sa

from . import models  # noqa: F401 (registers the tables)
from .database import SessionLocal
from .security import passwords
from .security.models import UserAccount, UserRole
from .security.permissions import ADMIN


def _create(db, username, password, full_name=''):
    problems = passwords.password_problems(password, username)
    if problems:
        raise SystemExit('Password not accepted: ' + ' '.join(problems))
    if db.scalar(sa.select(UserAccount).where(UserAccount.username == username)) is not None:
        raise SystemExit('The user "%s" already exists.' % username)
    db.add(UserAccount(username=username, full_name=full_name, password_hash=passwords.hash_password(password),
                       role_links=[UserRole(role=ADMIN)]))
    db.commit()
    print('Administrator "%s" created.' % username)


def create_admin(args):
    password = os.environ.get('ADMIN_PASSWORD') or getpass.getpass('Password: ')
    if not os.environ.get('ADMIN_PASSWORD') and password != getpass.getpass('Password (again): '):
        raise SystemExit('The passwords don\'t match.')
    with SessionLocal() as db:
        _create(db, args.username, password, args.full_name)


def ensure_admin(args):
    with SessionLocal() as db:
        exists = db.scalar(sa.select(sa.func.count()).select_from(UserAccount).join(UserRole).where(
            UserRole.role == ADMIN, UserAccount.is_active.is_(True)))
        if exists:
            return
        username, password = os.environ.get('ADMIN_USERNAME'), os.environ.get('ADMIN_PASSWORD')
        if not (username and password):
            print('WARNING: there is no administrator. Set ADMIN_USERNAME and ADMIN_PASSWORD, or run '
                  '"python -m app.manage create-admin <username>".', file=sys.stderr)
            return
        _create(db, username, password)


def main(argv=None):
    parser = argparse.ArgumentParser(prog='python -m app.manage')
    commands = parser.add_subparsers(dest='command', required=True)
    create = commands.add_parser('create-admin', help='create an administrator (asks for the password)')
    create.add_argument('username')
    create.add_argument('--full-name', default='')
    create.set_defaults(function=create_admin)
    ensure = commands.add_parser('ensure-admin', help='create the administrator given by ADMIN_USERNAME and '
                                                      'ADMIN_PASSWORD when there is none')
    ensure.set_defaults(function=ensure_admin)
    args = parser.parse_args(argv)
    args.function(args)


if __name__ == '__main__':
    main()
