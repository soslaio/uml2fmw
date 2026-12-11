# -*- coding: utf-8 -*-
"""Small helpers shared by the readers, the generator and the framework adapters."""

import keyword
import os
import re
import sys
import unicodedata

import yaml

PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))


def read_yaml(path, key=None, default=None):
    """Read a YAML file and return the whole document or the value of ``key``."""
    with open(path, encoding='utf-8') as stream:
        data = yaml.safe_load(stream) or {}
    if key is None:
        return data
    return data.get(key, default)


def short_dir(path, start=None):
    """Path relative to ``start`` (default: current directory), for log messages."""
    try:
        return os.path.relpath(path, start or os.getcwd())
    except ValueError:  # e.g. different drives on Windows
        return path


def strip_accents(text):
    """Remove diacritics: 'Endereço' -> 'Endereco'."""
    normalized = unicodedata.normalize('NFKD', text)
    return ''.join(c for c in normalized if not unicodedata.combining(c))


def snake_case(text):
    """Convert names like 'firstName', 'HTTPServer' or 'Data de Nascimento' to snake_case."""
    text = strip_accents(text or '').strip()
    text = re.sub(r'([A-Z]+)([A-Z][a-z])', r'\1_\2', text)
    text = re.sub(r'([a-z0-9])([A-Z])', r'\1_\2', text)
    text = re.sub(r'[^0-9a-zA-Z]+', '_', text)
    return re.sub(r'_+', '_', text).strip('_').lower()


def pascal_case(text):
    """Convert names like 'order item' or 'order_item' to PascalCase ('OrderItem')."""
    text = strip_accents(text or '')
    parts = re.split(r'[^0-9a-zA-Z]+', text)
    return ''.join(p[:1].upper() + p[1:] for p in parts if p)


def identifier(text, fallback='unnamed'):
    """Turn arbitrary text into a valid (ASCII) Python identifier."""
    text = strip_accents(text or '')
    text = re.sub(r'\W', '_', text, flags=re.ASCII)
    if not text or not text.strip('_'):
        text = fallback
    if text[0].isdigit():
        text = '_' + text
    if keyword.iskeyword(text):
        text += '_'
    return text


#: Longest name of a generated project: with the application label as prefix of the table names (``<label>_<model>``)
#: it keeps them under the 63 characters PostgreSQL accepts.
MAX_PACKAGE_LENGTH = 30

#: Names the generated applications use themselves: a package called like this would break them.
RESERVED_PACKAGES = ('django', 'config', 'test', 'tests', 'audit', 'accounts', 'axes')

#: Words that say nothing in a project name (articles, prepositions, conjunctions in Portuguese, English and Spanish,
#: and the words of the title of a diagram), dropped first when a derived name is too long.
STOP_WORDS = frozenset(
    'a o as os um uma de do da dos das em no na nos nas para por com e ou the of for and or an to in on with '
    'el la los las un una del y con diagram diagrama uml model modelo class classes classe classes'.split())


def is_reserved_package(name):
    """True for names that would shadow the standard library, a keyword or a module of the generated application."""
    stdlib = getattr(sys, 'stdlib_module_names', frozenset())
    return keyword.iskeyword(name) or name in stdlib or name in RESERVED_PACKAGES


def shorten_words(name, limit):
    """``name`` (snake_case) within ``limit`` characters: without stop words, then without its last words."""
    if len(name) <= limit:
        return name
    words = name.split('_')
    meaningful = [w for w in words if w not in STOP_WORDS]
    words = meaningful or words
    while len('_'.join(words)) > limit and len(words) > 1:
        words.pop()
    return '_'.join(words)[:limit].rstrip('_')


def package_name(text, fallback='project'):
    """Valid, importable package name for a project named ``text``, at most ``MAX_PACKAGE_LENGTH`` long.

    A long name is shortened (see :func:`shorten_words`). Names that would shadow standard library modules (e.g.
    'email') get a suffix, since a generated package with that name would break imports.
    """
    name = snake_case(text) or fallback
    name = shorten_words(name, MAX_PACKAGE_LENGTH - (1 if name[0].isdigit() else 0))
    if name[0].isdigit():
        name = '_' + name
    if is_reserved_package(name):
        name = shorten_words(name, MAX_PACKAGE_LENGTH - 4) + '_app'
    return name


def check_package_name(name):
    """Why ``name`` cannot be the name of a generated project (None when it can)."""
    if not re.fullmatch(r'[a-z][a-z0-9_]*', name or ''):
        return 'it must start with a lowercase letter and have only lowercase ASCII letters, digits and underscores'
    if len(name) > MAX_PACKAGE_LENGTH:
        return 'it has %d characters and the limit is %d' % (len(name), MAX_PACKAGE_LENGTH)
    if is_reserved_package(name):
        return 'it is a Python keyword, a standard library module or a name used by the generated applications'
    return None


def humanize(text):
    """'first_name' / 'firstName' -> 'First name'."""
    words = snake_case(text).replace('_', ' ')
    return words[:1].upper() + words[1:]


def parse_bool(value):
    """Interpret tagged values such as 'true', 'False', '1', 'yes'. Returns None if not boolean."""
    if isinstance(value, bool):
        return value
    normalized = str(value).strip().lower()
    if normalized in ('true', '1', 'yes', 'y', 'sim'):
        return True
    if normalized in ('false', '0', 'no', 'n', 'nao', 'não'):
        return False
    return None


def parse_int(value):
    """Integer value of ``value`` or None."""
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return None
