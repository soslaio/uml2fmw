# -*- coding: utf-8 -*-
"""Tests of tools/release.py, which prepares a release (changelog, commit and tag) without pushing.

They run it on a temporary git repository with a bare repository as its ``origin``, and git itself in isolation
(no global or system configuration, so signing or hooks of whoever runs the tests cannot interfere)."""

import datetime
import os
import subprocess
import sys

import pytest

from support import ROOT

sys.path.insert(0, os.path.join(ROOT, 'tools'))
import release  # noqa: E402
import release_notes  # noqa: E402

CHANGELOG = """Changes
=======

Intro text.

Unreleased
----------

Added
~~~~~
- Something new.

Fixed
~~~~~
- A fix.

0.7.0 (2020-01-01)
------------------

Added
~~~~~
- Old feature.
"""


def git(cwd, *args):
    result = subprocess.run(['git', '-C', str(cwd), *args], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    return result.stdout.strip()


@pytest.fixture
def repo(tmp_path, monkeypatch):
    """A repository on ``main`` with a changelog, the tag v0.7.0 and a bare ``origin`` that has both."""
    empty = tmp_path / 'gitconfig'
    empty.write_text('')
    monkeypatch.setenv('GIT_CONFIG_GLOBAL', str(empty))
    monkeypatch.setenv('GIT_CONFIG_NOSYSTEM', '1')
    bare = tmp_path / 'origin.git'
    git(tmp_path, 'init', '-q', '--bare', '-b', 'main', str(bare))
    work = tmp_path / 'work'
    git(tmp_path, 'init', '-q', '-b', 'main', str(work))
    for key, value in (('user.name', 'Test'), ('user.email', 'test@example.com'), ('commit.gpgsign', 'false'),
                       ('tag.gpgsign', 'false')):
        git(work, 'config', key, value)
    (work / 'CHANGES.rst').write_text(CHANGELOG, encoding='utf-8')
    git(work, 'add', 'CHANGES.rst')
    git(work, 'commit', '-q', '-m', 'first')
    git(work, 'tag', '-a', 'v0.7.0', '-m', 'uml2fmw 0.7.0')
    git(work, 'remote', 'add', 'origin', str(bare))
    git(work, 'push', '-q', '-u', 'origin', 'main', 'v0.7.0')
    return work


def snapshot(repo):
    """What a refused release must leave as it was."""
    return (git(repo, 'rev-parse', 'HEAD'), git(repo, 'tag', '--list'), git(repo, 'status', '--porcelain'),
            (repo / 'CHANGES.rst').read_text(encoding='utf-8'))


def run(repo, *args):
    return release.main(list(args), root=str(repo))


def refused(repo, capsys, *args, message):
    before = snapshot(repo)
    assert run(repo, *args) == 1
    assert message in capsys.readouterr().err
    assert snapshot(repo) == before


def remote_state(repo):
    return git(repo, 'ls-remote', 'origin')


# --- a release is prepared -----------------------------------------------------------------------------------------

def test_release_dates_the_section_commits_and_tags(repo, capsys):
    remote = remote_state(repo)
    assert run(repo, '0.8.0', '--date', '2027-01-15') == 0
    out = capsys.readouterr().out
    text = (repo / 'CHANGES.rst').read_text(encoding='utf-8')
    assert 'Unreleased\n----------\n\n0.8.0 (2027-01-15)\n------------------\n\nAdded\n' in text
    sections = {version: body for version, _, body in release_notes.sections(text)}
    assert sections['Unreleased'] == ''
    assert '- Something new.' in sections['0.8.0'] and '- A fix.' in sections['0.8.0']
    assert git(repo, 'log', '-1', '--format=%s') == 'chore: release 0.8.0'
    assert git(repo, 'show', '--name-only', '--format=', 'HEAD') == 'CHANGES.rst'
    assert git(repo, 'cat-file', '-t', 'v0.8.0') == 'tag'
    assert git(repo, 'rev-parse', 'v0.8.0^{commit}') == git(repo, 'rev-parse', 'HEAD')
    assert git(repo, 'status', '--porcelain') == ''
    assert remote_state(repo) == remote  # nothing was pushed
    assert out.rstrip().endswith('git push origin main v0.8.0')
    assert 'Nothing was pushed' in out


def test_release_notes_can_be_extracted_from_the_tagged_commit(repo):
    assert run(repo, '0.8.0') == 0
    tagged = git(repo, 'show', 'v0.8.0:CHANGES.rst')
    notes = release_notes.release_notes('v0.8.0', tagged)
    assert '- Something new.' in notes and '- A fix.' in notes and 'Old feature' not in notes


def test_release_date_defaults_to_today(repo):
    assert run(repo, '0.8.0') == 0
    assert f'0.8.0 ({datetime.date.today().isoformat()})' in (repo / 'CHANGES.rst').read_text(encoding='utf-8')


def test_untracked_files_are_left_alone(repo):
    (repo / 'notes.txt').write_text('draft')
    assert run(repo, '0.8.0') == 0
    assert git(repo, 'show', '--name-only', '--format=', 'HEAD') == 'CHANGES.rst'
    assert (repo / 'notes.txt').read_text() == 'draft'


def test_a_branch_ahead_of_its_upstream_is_accepted(repo):
    (repo / 'a.txt').write_text('a')
    git(repo, 'add', 'a.txt')
    git(repo, 'commit', '-q', '-m', 'more work')
    assert run(repo, '0.8.0') == 0


def test_the_push_command_names_the_remote_of_the_upstream(repo, capsys):
    git(repo, 'remote', 'rename', 'origin', 'upstream')
    assert run(repo, '0.8.0') == 0
    assert capsys.readouterr().out.rstrip().endswith('git push upstream main v0.8.0')


def test_another_branch_can_be_released(repo, capsys):
    git(repo, 'checkout', '-q', '-b', 'maintenance-0.7')
    assert run(repo, '0.7.1', '--branch', 'maintenance-0.7') == 0
    assert capsys.readouterr().out.rstrip().endswith('git push origin maintenance-0.7 v0.7.1')
    assert git(repo, 'rev-parse', '--abbrev-ref', 'HEAD') == 'maintenance-0.7'


def test_a_final_version_is_accepted_after_a_pre_release_tag(repo):
    git(repo, 'tag', '-a', 'v0.8.0rc1', '-m', 'uml2fmw 0.8.0rc1')
    assert run(repo, '0.8.0') == 0


# --- refusals leave everything as it was ---------------------------------------------------------------------------

@pytest.mark.parametrize('version', ['v1', '0.8', 'v0.8.0', '0.8.0.1', 'latest'])
def test_a_malformed_version_is_refused(repo, capsys, version):
    refused(repo, capsys, version, message='is not a version')


@pytest.mark.parametrize('version', ['0.8.0rc1', '0.8.0a1', '0.8.0.dev1'])
def test_a_pre_release_is_refused(repo, capsys, version):
    refused(repo, capsys, version, message='docs/releasing.md')


def test_an_existing_tag_is_refused(repo, capsys):
    refused(repo, capsys, '0.7.0', message='the tag v0.7.0 already exists')


def test_a_version_not_greater_than_the_latest_is_refused(repo, capsys):
    refused(repo, capsys, '0.6.5', message='is not greater than the latest release, 0.7.0')


@pytest.mark.parametrize('date', ['15/01/2027', '2027-13-01', '2027-02-30', 'today'])
def test_an_invalid_date_is_refused(repo, capsys, date):
    refused(repo, capsys, '0.8.0', '--date', date, message='date')


def test_a_date_before_the_latest_release_is_refused(repo, capsys):
    refused(repo, capsys, '0.8.0', '--date', '2019-12-31', message='earlier than the latest release date, 2020-01-01')


def test_modified_tracked_files_are_refused(repo, capsys):
    (repo / 'CHANGES.rst').write_text(CHANGELOG + '\nextra\n', encoding='utf-8')
    refused(repo, capsys, '0.8.0', message='uncommitted changes')


def test_staged_files_are_refused(repo, capsys):
    (repo / 'a.txt').write_text('a')
    git(repo, 'add', 'a.txt')
    refused(repo, capsys, '0.8.0', message='uncommitted changes')


def test_a_detached_head_is_refused(repo, capsys):
    git(repo, 'checkout', '-q', '--detach')
    refused(repo, capsys, '0.8.0', message='HEAD is detached')


def test_another_branch_is_refused_unless_given(repo, capsys):
    git(repo, 'checkout', '-q', '-b', 'feature')
    refused(repo, capsys, '0.8.0', message='the current branch is feature, not main')


def test_a_branch_behind_its_upstream_is_refused(repo, capsys, tmp_path):
    other = tmp_path / 'other'
    git(tmp_path, 'clone', '-q', str(tmp_path / 'origin.git'), str(other))
    git(other, 'config', 'user.name', 'Other')
    git(other, 'config', 'user.email', 'other@example.com')
    (other / 'b.txt').write_text('b')
    git(other, 'add', 'b.txt')
    git(other, 'commit', '-q', '-m', 'remote work')
    git(other, 'push', '-q', 'origin', 'main')
    git(repo, 'fetch', '-q')
    refused(repo, capsys, '0.8.0', message='behind its upstream')


def test_a_changelog_without_unreleased_is_refused(repo, capsys):
    (repo / 'CHANGES.rst').write_text(CHANGELOG.replace('Unreleased', 'Next'), encoding='utf-8')
    git(repo, 'commit', '-q', '-am', 'rename')
    refused(repo, capsys, '0.8.0', message='no "Unreleased" section')


def test_an_unreleased_without_entries_is_refused(repo, capsys):
    text = CHANGELOG.replace('Added\n~~~~~\n- Something new.\n\nFixed\n~~~~~\n- A fix.\n\n', '')
    (repo / 'CHANGES.rst').write_text(text, encoding='utf-8')
    git(repo, 'commit', '-q', '-am', 'empty')
    refused(repo, capsys, '0.8.0', message='nothing to release')


def test_a_group_without_entries_is_refused(repo, capsys):
    text = CHANGELOG.replace('- A fix.\n', '')
    (repo / 'CHANGES.rst').write_text(text, encoding='utf-8')
    git(repo, 'commit', '-q', '-am', 'empty group')
    refused(repo, capsys, '0.8.0', message='a group without entries: Fixed')


# --- dry run -------------------------------------------------------------------------------------------------------

def test_dry_run_shows_the_plan_and_changes_nothing(repo, capsys):
    before = snapshot(repo)
    assert run(repo, '0.8.0', '--dry-run') == 0
    out = capsys.readouterr().out
    assert '- Something new.' in out and 'chore: release 0.8.0' in out and 'v0.8.0' in out
    assert out.rstrip().endswith('git push origin main v0.8.0')
    assert snapshot(repo) == before


@pytest.mark.parametrize('args, message', [
    (['0.7.0'], 'already exists'),
    (['0.8'], 'is not a version'),
])
def test_dry_run_reports_the_same_errors(repo, capsys, args, message):
    refused(repo, capsys, *args, '--dry-run', message=message)


# --- failures ------------------------------------------------------------------------------------------------------

def test_a_rejected_commit_restores_the_changelog(repo, capsys):
    hook = repo / '.git' / 'hooks' / 'pre-commit'
    hook.write_text('#!/bin/sh\necho no >&2\nexit 1\n')
    hook.chmod(0o755)
    refused(repo, capsys, '0.8.0', message='git commit')
    assert git(repo, 'diff', '--cached', '--name-only') == ''


def test_a_tag_failure_keeps_the_commit_and_says_how_to_undo_it(repo, capsys, monkeypatch):
    def fail(root, version):
        raise release.ReleaseError('git tag failed: boom')

    monkeypatch.setattr(release, 'create_tag', fail)
    head = git(repo, 'rev-parse', 'HEAD')
    assert run(repo, '0.8.0') == 1
    err = capsys.readouterr().err
    assert 'git reset --soft HEAD~1' in err and 'git restore --staged --worktree CHANGES.rst' in err
    assert git(repo, 'log', '-1', '--format=%s') == 'chore: release 0.8.0'
    assert git(repo, 'rev-parse', 'HEAD~1') == head
    assert 'v0.8.0' not in git(repo, 'tag', '--list')
