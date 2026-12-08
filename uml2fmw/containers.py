# -*- coding: utf-8 -*-
"""Generic collection classes used by the UML model objects.

These replace the ``ListBase``/``DictBase``/``OrderedDictBase`` classes that
used to come from the external (and unpublished) ``gentle`` package. The
semantics the templates rely on are kept:

* iterating over a collection yields its *items* (not its keys);
* ``keys()`` and ``collection[key]`` work like a mapping;
* ``filter(attr[, value])`` returns a collection of the same type;
* ``find(attr, value)`` returns the first matching item or ``None``.
"""

_MISSING = object()


def _matches(item, attr, value):
    """Check whether ``item.attr`` is truthy (no value given) or equals ``value``."""
    current = getattr(item, attr, None)
    if value is _MISSING:
        return bool(current)
    return current == value


class ListBase(object):
    """Ordered list of model objects."""

    def __init__(self, data=None):
        self._items = list(data) if data is not None else []

    def __iter__(self):
        return iter(self._items)

    def __len__(self):
        return len(self._items)

    def __bool__(self):
        return bool(self._items)

    def __getitem__(self, index):
        return self._items[index]

    def __repr__(self):
        return '%s(%r)' % (type(self).__name__, self._items)

    def append(self, item):
        self._items.append(item)

    def filter(self, attr, value=_MISSING):
        """Items whose attribute ``attr`` is truthy or equals ``value``."""
        return type(self)([i for i in self._items if _matches(i, attr, value)])

    def find(self, attr, value=_MISSING):
        """First item whose attribute ``attr`` is truthy or equals ``value``."""
        for item in self._items:
            if _matches(item, attr, value):
                return item
        return None


class DictBase(object):
    """Insertion-ordered mapping of model objects.

    Subclasses set ``key_attr`` to the attribute used as the key when the
    collection is built from a plain iterable of objects.
    """

    key_attr = 'id'

    def __init__(self, data=None):
        self._items = {}
        if data is None:
            return
        if hasattr(data, 'items') and callable(data.items):
            self._items.update(data.items())
        else:
            for item in data:
                self.add(item)

    def __iter__(self):
        return iter(list(self._items.values()))

    def __len__(self):
        return len(self._items)

    def __bool__(self):
        return bool(self._items)

    def __contains__(self, key):
        return key in self._items

    def __getitem__(self, key):
        return self._items[key]

    def __repr__(self):
        return '%s(%r)' % (type(self).__name__, list(self._items))

    def add(self, item, key=None):
        """Add ``item`` keyed by ``key`` (or by its ``key_attr`` attribute)."""
        if key is None:
            key = getattr(item, self.key_attr)
        self._items[key] = item

    def get(self, key, default=None):
        return self._items.get(key, default)

    def remove(self, key):
        """Remove the item stored under ``key`` (no error if absent)."""
        self._items.pop(key, None)

    def keys(self):
        return list(self._items.keys())

    def values(self):
        return list(self._items.values())

    def items(self):
        return list(self._items.items())

    def filter(self, attr, value=_MISSING):
        """Items whose attribute ``attr`` is truthy or equals ``value``."""
        return type(self)({k: v for k, v in self._items.items() if _matches(v, attr, value)})

    def find(self, attr, value=_MISSING):
        """First item whose attribute ``attr`` is truthy or equals ``value``."""
        for item in self._items.values():
            if _matches(item, attr, value):
                return item
        return None


# Python 3.7+ dicts preserve insertion order, so both names are equivalent.
OrderedDictBase = DictBase
