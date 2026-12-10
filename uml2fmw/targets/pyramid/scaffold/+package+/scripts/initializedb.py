"""Create the tables and, when ADMIN_USERNAME and ADMIN_PASSWORD are set, the first administrator.

    initialize_<package>_db development.ini
"""

import os
import sys

import sqlalchemy as sa
import transaction
from pyramid.paster import get_appsettings, setup_logging
from pyramid.scripts.common import parse_vars

from .. import passwords
from ..models import get_engine, get_session_factory, get_tm_session
from ..models.meta import Base
from ..models.security import UserAccount, UserRole
from ..permissions import ADMIN


def usage(argv):
    cmd = os.path.basename(argv[0])
    print('usage: %s <config_uri> [var=value]\n'
          '(example: "ADMIN_USERNAME=admin ADMIN_PASSWORD=... %s development.ini")' % (cmd, cmd))
    sys.exit(1)


def main(argv=sys.argv):
    if len(argv) < 2:
        usage(argv)
    config_uri = argv[1]
    options = parse_vars(argv[2:])
    setup_logging(config_uri)
    settings = get_appsettings(config_uri, options=options)

    engine = get_engine(settings)
    Base.metadata.create_all(engine)

    username, password = os.environ.get('ADMIN_USERNAME'), os.environ.get('ADMIN_PASSWORD')
    session_factory = get_session_factory(engine)
    with transaction.manager:
        dbsession = get_tm_session(session_factory, transaction.manager)
        admins = dbsession.scalar(sa.select(sa.func.count()).select_from(UserAccount).join(UserRole).where(
            UserRole.role == ADMIN))
        if admins:
            return
        if not (username and password):
            print('WARNING: there is no administrator. Set ADMIN_USERNAME and ADMIN_PASSWORD and run this command '
                  'again.', file=sys.stderr)
            return
        problems = passwords.password_problems(password, username)
        if problems:
            sys.exit('Password not accepted: ' + ' '.join(problems))
        dbsession.add(UserAccount(username=username, password_hash=passwords.hash_password(password),
                                  role_links=[UserRole(role=ADMIN)]))
        print('Administrator "%s" created.' % username)
