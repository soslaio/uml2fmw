# -*- coding: utf-8 -*-
"""Tests of tools/release_notes.py, which the release workflow uses to check CHANGES.rst and write the notes."""

import os
import sys

import pytest

from conftest import ROOT

sys.path.insert(0, os.path.join(ROOT, 'tools'))
import release_notes  # noqa: E402

CHANGELOG = """Changes
=======

Intro text.

Unreleased
----------

Added
~~~~~
- Something new.

1.2.0 (2027-01-15)
------------------

Fixed
~~~~~
- The ``--force`` option, see `the docs <https://example.org/docs>`_.

1.1.0
-----
- Old entry without a date.
"""


def test_sections_are_read_newest_first():
    found = [(version, date) for version, date, _ in release_notes.sections(CHANGELOG)]
    assert found == [('Unreleased', None), ('1.2.0', '2027-01-15'), ('1.1.0', None)]


@pytest.mark.parametrize('version', ['1.2.0', 'v1.2.0'])
def test_notes_are_markdown(version):
    assert release_notes.release_notes(version, CHANGELOG) == (
        '### Fixed\n- The `--force` option, see [the docs](https://example.org/docs).\n')


@pytest.mark.parametrize('version, message', [
    ('1.1.0', 'has no date'),
    ('Unreleased', 'has no date'),
    ('2.0.0', 'no section for 2.0.0'),
])
def test_release_without_a_dated_section_fails(version, message):
    with pytest.raises(release_notes.ChangelogError, match=message):
        release_notes.release_notes(version, CHANGELOG)


def test_project_changelog():
    with open(os.path.join(ROOT, 'CHANGES.rst'), encoding='utf-8') as f:
        text = f.read()
    versions = [version for version, _, _ in release_notes.sections(text)]
    assert versions[0] == 'Unreleased'
    assert '0.6.0' in versions
    assert 'requires Python 3.12' in release_notes.release_notes('0.6.0', text)


def test_command_line(tmp_path, capsys):
    output = tmp_path / 'notes.md'
    assert release_notes.main(['v0.6.0', '-o', str(output)]) == 0
    assert output.read_text(encoding='utf-8').startswith('- **Breaking:**')
    assert release_notes.main(['99.0.0']) == 1
    assert 'no section for 99.0.0' in capsys.readouterr().err
