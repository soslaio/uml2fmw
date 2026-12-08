"""Roles (Django groups) and their permissions, kept in sync with roles.py."""

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.contrib.contenttypes.models import ContentType
from django.db.models.signals import m2m_changed, post_migrate

from . import roles

# Action of roles.py -> prefix of Django's permission codenames.
CODENAMES = {'view': 'view', 'create': 'add', 'update': 'change', 'delete': 'delete'}
# Applications whose permissions the 'admin' role gets entirely.
ADMIN_APPS = ('auth', 'audit', 'axes')


def sync_roles(app_config, **kwargs):
    """Create a group per role, with the permissions of roles.py (runs after 'migrate')."""
    for model in app_config.get_models():
        ContentType.objects.get_for_model(model)
    for name, _, _ in roles.ROLES:
        group, _ = Group.objects.get_or_create(name=name)
        permissions = []
        for model in app_config.get_models():
            allowed = roles.PERMISSIONS.get(model._meta.model_name)
            if allowed is None:
                continue
            content_type = ContentType.objects.get_for_model(model)
            for action, codename in CODENAMES.items():
                if name == roles.ADMIN or name in allowed[action]:
                    permissions.extend(Permission.objects.filter(
                        content_type=content_type, codename='%s_%s' % (codename, model._meta.model_name)))
        if name == roles.ADMIN:
            permissions.extend(Permission.objects.filter(content_type__app_label__in=ADMIN_APPS))
        group.permissions.set(permissions)


def admins_are_staff(sender, instance, action, reverse, model, pk_set, **kwargs):
    """Members of the 'admin' role can use the admin site (users, groups, audit log)."""
    if action not in ('post_add', 'post_remove', 'post_clear') or reverse:
        return
    is_admin = instance.is_superuser or instance.groups.filter(name=roles.ADMIN).exists()
    if instance.is_staff != is_admin:
        type(instance).objects.filter(pk=instance.pk).update(is_staff=is_admin)
        instance.is_staff = is_admin


def connect(app_config):
    post_migrate.connect(sync_roles, sender=app_config, dispatch_uid='sync-roles')
    m2m_changed.connect(admins_are_staff, sender=get_user_model().groups.through, dispatch_uid='admins-are-staff')
