# -*- coding: utf-8 -*-
"""Print the notes of one release from ``CHANGES.rst``, as Markdown for a GitHub release.

The release workflow (``.github/workflows/release.yml``) runs it with the version of the pushed tag: it fails, and
nothing is published, when ``CHANGES.rst`` has no section for that version or the section has no date.

Usage::

    python tools/release_notes.py 0.7.0            # Markdown notes of 0.7.0
    python tools/release_notes.py v0.7.0 -o notes.md
"""

import argparse
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHANGES = os.path.join(ROOT, 'CHANGES.rst')

# A release heading: "0.7.0 (2027-01-15)" or "Unreleased", underlined with "-".
HEADING = re.compile(r'^(?P<version>\S+)(?: \((?P<date>\d{4}-\d{2}-\d{2})\))?$')


class ChangelogError(Exception):
    """The changelog has no usable section for the version."""


def sections(text):
    """Yield ``(version, date, body)`` for every release section of the changelog, newest first."""
    lines = text.splitlines()
    starts = []
    for i in range(len(lines) - 1):
        match = HEADING.match(lines[i])
        underline = lines[i + 1]
        if match and underline and set(underline) == {'-'} and len(underline) >= len(lines[i]):
            starts.append((i, match.group('version'), match.group('date')))
    for n, (i, version, date) in enumerate(starts):
        end = starts[n + 1][0] if n + 1 < len(starts) else len(lines)
        yield version, date, '\n'.join(lines[i + 2:end]).strip('\n')


def rst_to_markdown(body):
    """Translate the reStructuredText used in the changelog into Markdown."""
    out = []
    for line in body.splitlines():
        if line and set(line) == {'~'} and out and len(line) >= len(out[-1]):
            out[-1] = '### ' + out[-1]  # the line above was a group heading (Added, Fixed...)
            continue
        line = re.sub(r'``([^`]+)``', r'`\1`', line)
        line = re.sub(r'`([^`<]+?) <([^>]+)>`_', r'[\1](\2)', line)
        out.append(line)
    return '\n'.join(out).strip('\n') + '\n'


def release_notes(version, text):
    """Return the Markdown notes of ``version`` (with or without a leading ``v``)."""
    version = version[1:] if version.startswith('v') else version
    for name, date, body in sections(text):
        if name == version:
            if not date:
                raise ChangelogError(f'the {version} section of CHANGES.rst has no date: "{version} (YYYY-MM-DD)"')
            if not body.strip():
                raise ChangelogError(f'the {version} section of CHANGES.rst is empty')
            return rst_to_markdown(body)
    raise ChangelogError(f'CHANGES.rst has no section for {version}: rename "Unreleased" to "{version} (YYYY-MM-DD)"')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('version', help='release version or tag, e.g. 0.7.0 or v0.7.0')
    parser.add_argument('-o', '--output', help='write the notes to this file instead of the standard output')
    args = parser.parse_args(argv)
    with open(CHANGES, encoding='utf-8') as f:
        text = f.read()
    try:
        notes = release_notes(args.version, text)
    except ChangelogError as exc:
        print(f'error: {exc}', file=sys.stderr)
        return 1
    if args.output:
        with open(args.output, 'w', encoding='utf-8') as f:
            f.write(notes)
    else:
        sys.stdout.write(notes)
    return 0


if __name__ == '__main__':
    sys.exit(main())
