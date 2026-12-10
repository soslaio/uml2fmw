# -*- coding: utf-8 -*-
"""Django target: models, admin, forms, CRUD views, URLs, templates and tests (see ``docs/frameworks/django.md``)."""

from ..base import FRAMEWORK, Target, scaffold_path
from .context import template_context

TARGET = Target('django', FRAMEWORK, template_context, scaffold_path(__file__))
