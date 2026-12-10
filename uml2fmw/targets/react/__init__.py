# -*- coding: utf-8 -*-
"""React (TypeScript) frontend for the API frameworks; it is generated into the ``frontend`` folder of the
application."""

from ..base import FRONTEND, Target, scaffold_path
from .context import template_context

TARGET = Target('react', FRONTEND, template_context, scaffold_path(__file__), folder='frontend')
