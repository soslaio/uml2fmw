# -*- coding: utf-8 -*-
"""What a generation target (a framework or a frontend) declares about itself.

A target is a self-contained folder of ``uml2fmw/targets``: the code that prepares the template variables, the
scaffold (the project templates) and a :class:`Target` declaration that the generator, the command line and the tests
read. Options are plain data: the command line and the Python API apply the same declaration.
"""

import keyword
import os
from dataclasses import dataclass
from typing import Callable

FRAMEWORK = 'framework'
FRONTEND = 'frontend'


def scaffold_path(module_file):
    """The ``scaffold`` folder next to the module (``__file__``) that declares a target."""
    return os.path.join(os.path.dirname(os.path.abspath(module_file)), 'scaffold')


@dataclass(frozen=True)
class Option:
    """A command line option that only concerns one target (e.g. ``--java-package`` of ``spring``)."""

    flag: str  # as typed on the command line: '--java-package'
    dest: str  # keyword given to the target's context builder: 'java_package'
    help: str
    metavar: str | None = None

    def __post_init__(self):
        if not self.flag.startswith('--') or len(self.flag) < 4 or ' ' in self.flag:
            raise ValueError('Invalid option flag "%s": it must look like "--name".' % self.flag)
        if not self.dest.isidentifier() or keyword.iskeyword(self.dest):
            raise ValueError('Invalid option name "%s" for %s: it must be a Python identifier.'
                             % (self.dest, self.flag))


@dataclass(frozen=True)
class Target:
    """A framework (``kind='framework'``) or a frontend (``kind='frontend'``) the generator can produce.

    ``context`` prepares the template variables and receives only the options the target declares as keywords:
    ``context(project, **options)`` for a framework, ``context(project, framework_context, **options)`` for a
    frontend, which needs the context of the framework it is generated with. ``scaffold`` is the folder with the
    project templates. A framework lists the ``frontends`` it accepts and the one it uses by default; a frontend is
    generated into ``folder`` inside the application (its name when not given).
    """

    name: str
    kind: str
    context: Callable
    scaffold: str
    options: tuple[Option, ...] = ()
    frontends: tuple[str, ...] = ()
    default_frontend: str | None = None
    folder: str | None = None

    def __post_init__(self):
        if self.kind not in (FRAMEWORK, FRONTEND):
            raise ValueError('Target "%s" has an invalid kind "%s".' % (self.name, self.kind))
        if self.kind == FRONTEND and (self.frontends or self.default_frontend):
            raise ValueError('Target "%s" is a frontend: it cannot accept frontends.' % self.name)
        if self.kind == FRAMEWORK and self.folder:
            raise ValueError('Target "%s" is a framework: only frontends have a folder.' % self.name)
        if self.default_frontend is not None and self.default_frontend not in self.frontends:
            raise ValueError('Target "%s": the default frontend "%s" is not one of its frontends.'
                             % (self.name, self.default_frontend))

    @property
    def is_framework(self):
        return self.kind == FRAMEWORK

    @property
    def is_frontend(self):
        return self.kind == FRONTEND

    @property
    def frontend_folder(self):
        """Folder of the application where a frontend is generated."""
        return self.folder or self.name
