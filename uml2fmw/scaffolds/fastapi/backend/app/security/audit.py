"""Records of the audit log."""

from fastapi.encoders import jsonable_encoder

from .models import AuditLogEntry


def client_ip(request):
    return (request.client.host if request is not None and request.client else '') or ''


def record(db, action, user=None, entity='', obj_pk='', label='', changes=None, request=None, username=None):
    """Add an entry to the audit log (committed with the current transaction)."""
    db.add(AuditLogEntry(
        user_id=user.id if user is not None else None,
        username=username if username is not None else (user.username if user is not None else ''),
        action=action, entity=entity, object_pk=str(obj_pk or ''), object_label=str(label or '')[:255],
        changes=jsonable_encoder(changes) if changes is not None else None, ip_address=client_ip(request)[:45]))
