# -*- coding: utf-8 -*-
"""The example models in ``examples/``: they are up to date and there are enough of them."""

import os
import sys

from support import EXAMPLES, ROOT, run


def test_examples_are_up_to_date():
    run([sys.executable, os.path.join(ROOT, 'tools', 'build_examples.py'), '--check'], cwd=ROOT)


def test_there_are_enough_examples():
    assert len(EXAMPLES) >= 10
