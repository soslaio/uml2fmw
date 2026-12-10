"""Create the first administrator from ADMIN_USERNAME / ADMIN_PASSWORD / ADMIN_EMAIL when there is none.

Used when the container starts; interactively, use 'python manage.py createsuperuser'.
"""

import os

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError

from ...roles import ADMIN


class Command(BaseCommand):
    help = 'Create the administrator given by ADMIN_USERNAME and ADMIN_PASSWORD if there is no administrator.'

    def handle(self, *args, **options):
        User = get_user_model()
        if User.objects.filter(is_superuser=True, is_active=True).exists():
            return
        username, password = os.environ.get('ADMIN_USERNAME'), os.environ.get('ADMIN_PASSWORD')
        if not (username and password):
            self.stderr.write('WARNING: there is no administrator. Set ADMIN_USERNAME and ADMIN_PASSWORD, or run '
                              '"python manage.py createsuperuser".')
            return
        user = User(username=username, email=os.environ.get('ADMIN_EMAIL', ''))
        try:
            validate_password(password, user)
        except ValidationError as error:
            raise CommandError('Password not accepted: ' + ' '.join(error.messages))
        user.set_password(password)
        user.is_staff = user.is_superuser = True
        user.save()
        group, _ = Group.objects.get_or_create(name=ADMIN)
        user.groups.add(group)
        self.stdout.write('Administrator "%s" created.' % username)
