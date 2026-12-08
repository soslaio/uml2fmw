# -*- coding: utf-8 -*-
"""Target frameworks: each one provides extra template variables for its scaffold."""

from . import django, fastapi, pyramid, react, spring

#: Framework name -> function building the extra template context from a project.
CONTEXT_BUILDERS = {
    'django': django.template_context,
    'fastapi': fastapi.template_context,
    'pyramid': pyramid.template_context,
    'spring': spring.template_context,
}

#: Frontend name -> function adding the frontend variables to the framework's context.
FRONTEND_BUILDERS = {
    'react': react.template_context,
}


def template_context(framework, project, frontend=None, options=None):
    """Template variables for ``framework`` (always includes ``project`` and ``frontend``).

    The special ``file_expansions`` variable maps file name tokens to the list of
    ``(value, extra variables)`` used to render one file per item (e.g. per model), and
    ``path_replacements`` maps folder name tokens to the (possibly nested) path they stand for.
    """
    context = {'project': project, 'frontend': frontend}
    builder = CONTEXT_BUILDERS.get(framework)
    if builder is not None:
        context.update(builder(project, frontend=frontend, **(options or {})))
    if frontend is not None:
        context.update(FRONTEND_BUILDERS[frontend](project, context))
    return context
