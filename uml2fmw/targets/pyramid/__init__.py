# -*- coding: utf-8 -*-
"""Pyramid target (legacy): SQLAlchemy models with colander/deform forms (see ``docs/frameworks/pyramid.md``)."""

from ..base import FRAMEWORK, Target, scaffold_path
from .context import template_context

TARGET = Target('pyramid', FRAMEWORK, template_context, scaffold_path(__file__))
