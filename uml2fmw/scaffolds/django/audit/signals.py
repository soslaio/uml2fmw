"""Record sign-ins and the changes to the models of the audited applications (settings.AUDIT_APPS)."""

import json

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.signals import user_logged_in, user_logged_out, user_login_failed
from django.core.serializers.json import DjangoJSONEncoder
from django.db.models.signals import m2m_changed, post_delete, post_save, pre_save

from . import context
from .models import AuditEntry

# Never written to the audit log.
SECRET_FIELDS = frozenset(['password'])


def _value(instance, field):
    value = field.value_from_object(instance)
    return json.loads(json.dumps(value, cls=DjangoJSONEncoder, default=str))


def _snapshot(instance):
    return dict((field.attname, _value(instance, field)) for field in instance._meta.concrete_fields)


def _audited(sender):
    return sender._meta.app_label in getattr(settings, 'AUDIT_APPS', ()) and sender is not AuditEntry


def record(action, instance=None, changes=None, user=None, username=None, request=None):
    user = user if user is not None else context.current_user()
    entry = AuditEntry(action=action, user=user if user is not None and user.pk else None,
                       username=username if username is not None else (user.get_username() if user else ''),
                       ip_address=context.client_ip(request), changes=changes)
    if instance is not None:
        entry.entity = instance._meta.label_lower
        entry.object_pk = str(instance.pk)
        entry.object_label = str(instance)[:255]
    entry.save()


def _hide_secrets(changes):
    for name in SECRET_FIELDS & set(changes):
        changes[name] = 'changed'
    return changes


def before_save(sender, instance, raw=False, **kwargs):
    if raw or not _audited(sender) or instance.pk is None:
        return
    try:
        instance._audit_before = _snapshot(sender._base_manager.get(pk=instance.pk))
    except sender.DoesNotExist:
        pass


def after_save(sender, instance, created, raw=False, **kwargs):
    if raw or not _audited(sender):
        return
    after = _snapshot(instance)
    if created:
        record('create', instance, _hide_secrets(dict(after)))
        return
    before = getattr(instance, '_audit_before', {})
    changes = dict((name, [before.get(name), value]) for name, value in after.items() if before.get(name) != value)
    changes.pop('last_login', None)  # updated by every sign-in
    if changes:
        record('update', instance, _hide_secrets(changes))


def after_delete(sender, instance, **kwargs):
    if _audited(sender):
        record('delete', instance)


def many_to_many(sender, instance, action, pk_set, **kwargs):
    if action in ('post_add', 'post_remove', 'post_clear') and _audited(type(instance)):
        field = next((f.name for f in instance._meta.many_to_many if f.remote_field.through is sender), 'relation')
        record('update', instance, {field: {action[5:]: sorted(map(str, pk_set or []))}})


def logged_in(sender, request, user, **kwargs):
    record('login', user=user, request=request)


def logged_out(sender, request, user, **kwargs):
    if user is not None:
        record('logout', user=user, request=request)


def login_failed(sender, credentials, request=None, **kwargs):
    username = str(credentials.get(get_user_model().USERNAME_FIELD, credentials.get('username', '')))[:150]
    record('login_failed', username=username, request=request)


def connect():
    pre_save.connect(before_save, dispatch_uid='audit-pre-save')
    post_save.connect(after_save, dispatch_uid='audit-post-save')
    post_delete.connect(after_delete, dispatch_uid='audit-post-delete')
    m2m_changed.connect(many_to_many, dispatch_uid='audit-m2m')
    user_logged_in.connect(logged_in, dispatch_uid='audit-logged-in')
    user_logged_out.connect(logged_out, dispatch_uid='audit-logged-out')
    user_login_failed.connect(login_failed, dispatch_uid='audit-login-failed')
