# -*- coding: utf-8 -*-
"""FastAPI target: SQLAlchemy models, Pydantic schemas, CRUD routers and Alembic migrations, with an optional
React frontend (see ``docs/frameworks/fastapi-react.md``)."""

from ..base import FRAMEWORK, Target, scaffold_path
from .context import template_context

TARGET = Target('fastapi', FRAMEWORK, template_context, scaffold_path(__file__),
                frontends=('react',), default_frontend='react')
