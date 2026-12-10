# Releasing uml2fmw

## Versions

uml2fmw follows [Semantic Versioning](https://semver.org/): `MAJOR.MINOR.PATCH`. Before 1.0, a breaking change
(for example, dropping a Python version or changing the generated code in a way that needs manual work) raises the
minor version; fixes raise the patch version.

The version is not written in the code. [setuptools-scm](https://setuptools-scm.readthedocs.io/) reads it from the
latest git tag when the package is built or installed:

| Checkout                          | Version                          |
|-----------------------------------|----------------------------------|
| exactly on the tag `v0.7.0`       | `0.7.0`                          |
| 3 commits after `v0.7.0`          | `0.7.1.dev3+g1a2b3c4`            |
| with uncommitted changes          | the above plus `.dYYYYMMDD`      |

`uml2fmw --version` and `uml2fmw.__version__` show the version of the installed package. An editable install
(`pip install -e .`) keeps the version it had when it was installed: install it again to see a newer tag.

## Changelog

[CHANGES.rst](../CHANGES.rst) follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Every change that
users can notice gets an entry under **Unreleased**, in the same pull request, grouped by:

- **Added**: new features.
- **Changed**: changes in existing behaviour (mark breaking ones with `**Breaking:**`).
- **Deprecated**: features that will be removed.
- **Removed**: features removed.
- **Fixed**: bug fixes.
- **Security**: vulnerabilities fixed, in the generator or in the generated applications.

Entries are written for users (what changed for them and what they must do), not as a copy of the commit messages.

## Making a release

1. Make sure `main` is green in the [Tests](../.github/workflows/tests.yml) workflow.
2. In `CHANGES.rst`, rename `Unreleased` to the new version and the date, and start a new empty `Unreleased`
   section above it:

   ```rst
   Unreleased
   ----------

   0.7.0 (2027-01-15)
   ------------------
   ```

   Check the notes with `python tools/release_notes.py 0.7.0`.
3. Commit (`chore: release 0.7.0`), then tag that commit and push both:

   ```bash
   git tag -a v0.7.0 -m "uml2fmw 0.7.0"
   git push origin main v0.7.0
   ```

The [Release](../.github/workflows/release.yml) workflow then:

1. extracts the notes of the version from `CHANGES.rst` (it stops if there is no dated section for it);
2. builds the sdist and the wheel, checks them with `twine check` and checks that their version is the tag's;
3. publishes them to PyPI through Trusted Publishing;
4. creates the GitHub release with the notes and the built files (marked as a pre-release for tags such as
   `v0.7.0rc1`).

If the workflow fails before publishing, fix the problem, delete the tag (`git push --delete origin v0.7.0` and
`git tag -d v0.7.0`) and tag again. A version published on PyPI cannot be replaced: release a new patch version.

## One-time setup

- **PyPI**: on pypi.org, add a *trusted publisher* for the project `uml2fmw` (before the first release, a "pending
  publisher"): owner `soslaio`, repository `uml2fmw`, workflow `release.yml`, environment `pypi`. No API token is
  stored in the repository.
- **GitHub**: create the `pypi` environment (Settings → Environments). Requiring a reviewer there makes every
  release wait for a manual approval before it is published. A tag protection rule (Settings → Rules) for `v*`
  limits who can start a release.
