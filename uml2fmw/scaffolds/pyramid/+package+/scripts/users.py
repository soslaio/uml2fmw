"""Manage the users (this application has no user administration pages).

    <package>_users development.ini list
    <package>_users development.ini add USERNAME --roles editor,viewer    # asks for the password
    <package>_users development.ini roles USERNAME --roles viewer
    <package>_users development.ini password USERNAME                    # asks for the new password
    <package>_users development.ini deactivate USERNAME
"""

import argparse
import getpass
import sys

import sqlalchemy as sa
import transaction
from pyramid.paster import get_appsettings, setup_logging

from .. import passwords
from ..models import get_engine, get_session_factory, get_tm_session
from ..models.security import UserAccount, UserRole, utcnow
from ..permissions import ROLE_NAMES


def _roles(text):
    roles = sorted(set(r.strip() for r in (text or '').split(',') if r.strip()))
    unknown = [r for r in roles if r not in ROLE_NAMES]
    if unknown:
        sys.exit('Unknown roles: %s (available: %s).' % (', '.join(unknown), ', '.join(sorted(ROLE_NAMES))))
    return roles


def _password(username):
    password = getpass.getpass('Password: ')
    if password != getpass.getpass('Password (again): '):
        sys.exit('The passwords don\'t match.')
    problems = passwords.password_problems(password, username)
    if problems:
        sys.exit(' '.join(problems))
    return password


def main(argv=sys.argv):
    parser = argparse.ArgumentParser(prog=argv[0])
    parser.add_argument('config_uri')
    parser.add_argument('command', choices=['list', 'add', 'roles', 'password', 'deactivate', 'activate'])
    parser.add_argument('username', nargs='?')
    parser.add_argument('--roles', default='')
    args = parser.parse_args(argv[1:])
    setup_logging(args.config_uri)
    engine = get_engine(get_appsettings(args.config_uri))
    with transaction.manager:
        db = get_tm_session(get_session_factory(engine), transaction.manager)
        if args.command == 'list':
            for user in db.scalars(sa.select(UserAccount).order_by(UserAccount.username)):
                print('%-20s %-8s %s' % (user.username, 'active' if user.is_active else 'inactive',
                                         ', '.join(user.roles)))
            return
        if not args.username:
            sys.exit('A username is required.')
        user = db.scalar(sa.select(UserAccount).where(UserAccount.username == args.username))
        if args.command == 'add':
            if user is not None:
                sys.exit('The user already exists.')
            db.add(UserAccount(username=args.username, password_hash=passwords.hash_password(_password(args.username)),
                               role_links=[UserRole(role=r) for r in _roles(args.roles)]))
            return
        if user is None:
            sys.exit('Unknown user.')
        if args.command == 'roles':
            user.role_links = [UserRole(role=r) for r in _roles(args.roles)]
        elif args.command == 'password':
            user.password_hash = passwords.hash_password(_password(user.username))
            user.password_changed_at = utcnow()  # ends the user's sessions
        else:
            user.is_active = args.command == 'activate'
