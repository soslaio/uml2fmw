# -*- coding: utf-8 -*-
"""uml2fmw: generates web applications (Django, FastAPI + React, Spring Boot + React) from UML class models."""

from importlib.metadata import PackageNotFoundError, version

try:
    # Written at install time by setuptools-scm from the latest git tag (see docs/releasing.md).
    __version__ = version('uml2fmw')
except PackageNotFoundError:  # running from a source tree that was never installed
    __version__ = '0+unknown'
