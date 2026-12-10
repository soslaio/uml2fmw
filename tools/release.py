# -*- coding: utf-8 -*-
"""Prepare a release of uml2fmw locally, from CHANGES.rst. It never pushes.

It dates the *Unreleased* section as ``X.Y.Z (YYYY-MM-DD)``, starts a new empty one, checks that the result is
accepted as release notes by ``tools/release_notes.py`` (what the release workflow runs), commits ``CHANGES.rst``
as ``chore: release X.Y.Z`` and creates the annotated tag ``vX.Y.Z``. Then it prints the ``git push`` command that
publishes them: pushing the tag starts the release workflow, which publishes to PyPI, so that step is yours.

Everything is checked before anything is changed (final version greater than the latest release, tracked files
unchanged, on the main branch and not behind its upstream, *Unreleased* with items). Pre-releases (``X.Y.ZrcN``)
are not prepared by this script: see ``docs/releasing.md``.

Usage::

    python tools/release.py 0.8.0 --dry-run     # show what would happen
    python tools/release.py 0.8.0               # prepare the release (commit and tag, no push)
    python tools/release.py 0.8.0 --date 2027-01-15 --branch maintenance-0.7
"""

import argparse
import datetime
import os
import re
import subprocess
import sys

import release_notes

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHANGELOG = 'CHANGES.rst'

FINAL_VERSION = re.compile(r'^\d+\.\d+\.\d+$')
PRE_RELEASE = re.compile(r'^\d+\.\d+\.\d+(?:\.?(?:a|b|rc|dev)\d+)$')
FINAL_TAG = re.compile(r'^v(\d+)\.(\d+)\.(\d+)$')
DATE = re.compile(r'^\d{4}-\d{2}-\d{2}$')


class ReleaseError(Exception):
    """A condition that stops the release; nothing has been changed when it is raised before the write."""


def git(root, *args, check=True):
    """Run ``git -C root ...`` and return its standard output without the final newline."""
    result = subprocess.run(['git', '-C', root, *args], capture_output=True, text=True)
    if check and result.returncode != 0:
        message = (result.stderr or result.stdout).strip()
        raise ReleaseError(f'git {" ".join(args)} failed: {message}')
    return result.stdout.rstrip('\n') if result.returncode == 0 else None


def check_version(root, version):
    """Accept only a final ``X.Y.Z`` whose tag does not exist and that is greater than the latest final tag."""
    if PRE_RELEASE.match(version):
        raise ReleaseError(f'{version} is a pre-release, which this script does not prepare: follow the manual '
                           'steps in docs/releasing.md')
    if not FINAL_VERSION.match(version):
        raise ReleaseError(f'"{version}" is not a version: use three numbers without prefix, such as 0.8.0')
    tags = git(root, 'tag', '--list', 'v*').split()
    if f'v{version}' in tags:
        raise ReleaseError(f'the tag v{version} already exists')
    latest = max((tuple(int(n) for n in m.groups()) for m in map(FINAL_TAG.match, tags) if m), default=None)
    new = tuple(int(n) for n in version.split('.'))
    if latest is not None and new <= latest:
        raise ReleaseError(f'{version} is not greater than the latest release, {".".join(map(str, latest))}')


def check_repository(root, branch):
    """The tracked files are unchanged, HEAD is on ``branch`` and the branch is not behind its upstream."""
    if git(root, 'status', '--porcelain', '--untracked-files=no'):
        raise ReleaseError('there are uncommitted changes in tracked files: commit or stash them first')
    current = git(root, 'symbolic-ref', '--short', '-q', 'HEAD', check=False)
    if not current:
        raise ReleaseError(f'HEAD is detached: check out {branch} first')
    if current != branch:
        raise ReleaseError(f'the current branch is {current}, not {branch} (use --branch to release from another)')
    if git(root, 'rev-parse', '--abbrev-ref', '--symbolic-full-name', '@{upstream}', check=False):
        behind = int(git(root, 'rev-list', '--count', 'HEAD..@{upstream}'))
        if behind:
            raise ReleaseError(f'{branch} is {behind} commit(s) behind its upstream (as last fetched): '
                               'run git fetch and update the branch first')


def remote_of(root, branch):
    """The remote the branch pushes to: the one of its upstream, or origin."""
    return git(root, 'config', '--get', f'branch.{branch}.remote', check=False) or 'origin'


def check_unreleased(text):
    """*Unreleased* exists, has at least one item and has no group heading without items."""
    body = None
    for version, date, section in release_notes.sections(text):
        if version == 'Unreleased' and not date:
            body = section
            break
    if body is None:
        raise ReleaseError('CHANGES.rst has no "Unreleased" section (a line "Unreleased" underlined with "-")')
    lines = body.splitlines()
    groups = {}  # group heading -> number of items
    current = None
    for i, line in enumerate(lines):
        if line and set(line) == {'~'} and i > 0:
            current = lines[i - 1].strip()
            groups[current] = 0
        elif line.startswith('- '):
            if current is not None:
                groups[current] += 1
    if not any(line.startswith('- ') for line in lines):
        raise ReleaseError('there is nothing to release: the Unreleased section of CHANGES.rst has no entries')
    empty = [name for name, items in groups.items() if not items]
    if empty:
        raise ReleaseError(f'the Unreleased section has a group without entries: {", ".join(empty)}')


def check_date(text, date):
    """``YYYY-MM-DD``, a real date, not earlier than the newest dated section."""
    if not DATE.match(date):
        raise ReleaseError(f'"{date}" is not a date: use YYYY-MM-DD')
    try:
        datetime.date.fromisoformat(date)
    except ValueError:
        raise ReleaseError(f'"{date}" is not a valid date')
    dates = [d for _, d, _ in release_notes.sections(text) if d]
    if dates and date < max(dates):
        raise ReleaseError(f'{date} is earlier than the latest release date, {max(dates)}')


def dated_changelog(text, version, date):
    """Return ``text`` with the new heading ``version (date)`` right below the Unreleased heading."""
    lines = text.split('\n')
    for i in range(len(lines) - 1):
        if lines[i] == 'Unreleased' and lines[i + 1] and set(lines[i + 1]) == {'-'}:
            heading = f'{version} ({date})'
            new = ['', heading, '-' * len(heading)]
            if lines[i + 2:i + 3] != ['']:
                new.append('')
            return '\n'.join(lines[:i + 2] + new + lines[i + 2:])
    raise ReleaseError('CHANGES.rst has no "Unreleased" section (a line "Unreleased" underlined with "-")')


def prepare(root, version, date, branch):
    """Run every check and return ``(old_text, new_text, notes)``; nothing is changed."""
    check_version(root, version)
    check_repository(root, branch)
    with open(os.path.join(root, CHANGELOG), encoding='utf-8') as f:
        old = f.read()
    check_unreleased(old)
    check_date(old, date)
    new = dated_changelog(old, version, date)
    try:
        notes = release_notes.release_notes(version, new)
    except release_notes.ChangelogError as exc:
        raise ReleaseError(f'the new section would not be accepted as release notes: {exc}')
    return old, new, notes


def create_tag(root, version):
    git(root, 'tag', '-a', f'v{version}', '-m', f'uml2fmw {version}')


def write_release(root, version, old, new):
    """Write, commit and tag. Restores the file if writing or committing fails; keeps the commit if the tag fails."""
    path = os.path.join(root, CHANGELOG)
    try:
        with open(path, 'w', encoding='utf-8') as f:
            f.write(new)
        git(root, 'add', CHANGELOG)
        git(root, 'commit', '-q', '-m', f'chore: release {version}')
    except (ReleaseError, OSError):
        git(root, 'reset', '-q', '--', CHANGELOG, check=False)
        with open(path, 'w', encoding='utf-8') as f:
            f.write(old)
        raise
    try:
        create_tag(root, version)
    except ReleaseError as exc:
        raise ReleaseError(f'{exc}\nthe commit "chore: release {version}" was created and kept. To undo it:\n'
                           '  git reset --soft HEAD~1\n  git restore --staged --worktree CHANGES.rst')


def main(argv=None, root=ROOT):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('version', help='final version to release, such as 0.8.0')
    parser.add_argument('--date', help='release date, YYYY-MM-DD (default: today)')
    parser.add_argument('--branch', default='main', help='branch to release from (default: main)')
    parser.add_argument('--dry-run', action='store_true', help='check everything and show the plan, changing nothing')
    args = parser.parse_args(argv)
    date = args.date or datetime.date.today().isoformat()
    try:
        old, new, notes = prepare(root, args.version, date, args.branch)
        remote = remote_of(root, args.branch)
        tag = f'v{args.version}'
        push = f'git push {remote} {args.branch} {tag}'
        if args.dry_run:
            print(f'Dry run: nothing will be changed. Release {args.version} ({date}) would have these notes:\n')
            print(notes)
            print(f'Then it would commit CHANGES.rst as "chore: release {args.version}" and tag it {tag}.')
            print(f'You would publish it with:\n\n  {push}')
            return 0
        write_release(root, args.version, old, new)
    except ReleaseError as exc:
        print(f'error: {exc}', file=sys.stderr)
        return 1
    print(f'Release {args.version} prepared: commit "chore: release {args.version}" and tag {tag}. '
          'Nothing was pushed.\nReview it (git show), then publish it, which starts the release workflow:\n')
    print(f'  {push}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
