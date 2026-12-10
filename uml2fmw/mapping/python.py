# -*- coding: utf-8 -*-
"""Python source helpers shared by the targets that generate Python code (Django, FastAPI and Pyramid)."""


def py_literal(value):
    """Python source of a literal value."""
    return repr(value)


def docstring(text, indent='    '):
    """Docstring source for ``text`` (safe for any content)."""
    text = (text or '').strip().replace('\\', '\\\\').replace('"""', '\\"\\"\\"')
    if not text:
        return ''
    lines = text.splitlines()
    if len(lines) == 1:
        return '"""%s"""' % lines[0]
    body = '\n'.join((indent + line) if line.strip() else '' for line in lines[1:])
    return '"""%s\n%s\n%s"""' % (lines[0], body, indent)
