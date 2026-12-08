# -*- coding: utf-8 -*-
"""
Backwards compatible script that turns a UML model into a Pyramid application.

Usage:
    uml2pyramid.py [--show-code | -c] [--show-object | -o] [--compile] ARQUIVO

Prefer the ``uml2fmw`` command, which also generates Django applications::

    uml2fmw ARQUIVO --framework pyramid
"""

import os
import sys

__author__ = u'Rogério Pereira'


def translate_arguments(argv):
    """Map the options of this script to the ones of ``uml2fmw``."""
    translated = ['--framework', 'pyramid']
    for arg in argv:
        translated.append('--show-object' if arg in ('-o', '--show-object') else arg)
    return translated


if __name__ == '__main__':
    # Allow running this file directly ('python uml2pyramid.py model.xml').
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from uml2fmw.cli import main
    sys.exit(main(translate_arguments(sys.argv[1:])))
