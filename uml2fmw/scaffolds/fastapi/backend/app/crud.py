"""Generic create/read/update/delete operations used by the routers (changes are written to the audit log)."""

import sqlalchemy as sa
from fastapi import HTTPException, status
from fastapi.encoders import jsonable_encoder
from sqlalchemy.exc import IntegrityError

from .security import audit


def get_object(db, model, pk):
    """Object of ``model`` with primary key ``pk`` (404 if it doesn't exist)."""
    obj = db.get(model, pk)
    if obj is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail='%s %s not found.' % (model.__name__, pk))
    return obj


def list_objects(db, model, offset, limit, order_by):
    """Page of objects: {'items': [...], 'total': n}."""
    total = db.scalar(sa.select(sa.func.count()).select_from(model))
    items = db.scalars(sa.select(model).order_by(*order_by).offset(offset).limit(limit)).all()
    return {'items': items, 'total': total}


def split_values(data, many_to_many):
    """Values of a Create/Update schema: (column values, many-to-many values).

    ``many_to_many`` maps the schema field (e.g. 'author_ids') to (relationship attribute, related model,
    primary key attribute of the related model). Only the fields sent by the client are returned.
    """
    values = data.model_dump(exclude_unset=True)
    many = {}
    for key, (attribute, model, pk) in many_to_many.items():
        if key in values:
            many[attribute] = (model, pk, values.pop(key))
    return values, many


def _related_objects(db, model, pk, ids):
    ids = list(dict.fromkeys(ids or []))
    if not ids:
        return []
    objects = db.scalars(sa.select(model).where(pk.in_(ids))).all()
    if len(objects) != len(ids):
        found = set(sa.inspect(obj).identity[0] for obj in objects)
        missing = ', '.join(str(i) for i in ids if i not in found)
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                            detail='%s not found: %s.' % (model.__name__, missing))
    return objects


def _commit(db, message):
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, detail='%s (%s)' % (message, error.orig)) from error


def _pk(obj):
    identity = sa.inspect(obj).identity
    return identity[0] if identity else None


def save_object(db, obj, values, many, user, resource, request=None):
    """Set the values of ``obj``, save it and record the change (409 if a database constraint is violated)."""
    creating = sa.inspect(obj).transient
    changes = {}
    for name, value in values.items():
        old = None if creating else getattr(obj, name)
        if creating or old != value:
            changes[name] = value if creating else [old, value]
        setattr(obj, name, value)
    for attribute, (model, pk, ids) in many.items():
        related = _related_objects(db, model, pk, ids)
        old = [_pk(o) for o in getattr(obj, attribute)] if not creating else []
        new = [_pk(o) for o in related]
        if creating or sorted(map(str, old)) != sorted(map(str, new)):
            changes[attribute] = new if creating else [old, new]
        setattr(obj, attribute, related)
    db.add(obj)
    try:
        db.flush()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT,
                            detail='The data violates a database constraint. (%s)' % error.orig) from error
    if creating or changes:
        audit.record(db, 'create' if creating else 'update', user=user, entity=resource, obj_pk=_pk(obj),
                     label=str(obj), changes=jsonable_encoder(changes), request=request)
    _commit(db, 'The data violates a database constraint.')
    db.refresh(obj)
    return obj


def delete_object(db, obj, user, resource, request=None):
    """Delete ``obj`` and record it (409 if other records reference it)."""
    audit.record(db, 'delete', user=user, entity=resource, obj_pk=_pk(obj), label=str(obj), request=request)
    db.delete(obj)
    _commit(db, 'This record cannot be deleted because other records reference it.')
