# -*- coding: utf-8 -*-
"""Generation targets: the frameworks and frontends the generator can produce.

The registry is an explicit list: adding a target means adding its folder and one line in ``TARGET_LIST``.
"""

from . import django, fastapi, pyramid, react, spring


def build_registry(targets):
    """``{name: target}`` of the given targets, after checking that they are consistent.

    Raises :class:`ValueError` for a repeated name, a frontend that is unknown or is not a frontend, and an option
    flag or name declared twice.
    """
    registry = {}
    for target in targets:
        if target.name in registry:
            raise ValueError('Duplicate target "%s".' % target.name)
        registry[target.name] = target
    flags, dests = {}, {}
    for target in registry.values():
        for frontend in target.frontends:
            if frontend not in registry:
                raise ValueError('Target "%s" accepts the unknown frontend "%s".' % (target.name, frontend))
            if not registry[frontend].is_frontend:
                raise ValueError('Target "%s" accepts "%s", which is not a frontend.' % (target.name, frontend))
        for option in target.options:
            for taken, value, what in ((flags, option.flag, 'flag'), (dests, option.dest, 'name')):
                if value in taken:
                    raise ValueError('The option %s "%s" of "%s" is also declared by "%s".'
                                     % (what, value, target.name, taken[value]))
                taken[value] = target.name
    return registry


TARGET_LIST = (
    django.TARGET,
    fastapi.TARGET,
    pyramid.TARGET,
    spring.TARGET,
    react.TARGET,
)

TARGETS = build_registry(TARGET_LIST)


def frameworks():
    """The framework targets, sorted by name."""
    return sorted((t for t in TARGETS.values() if t.is_framework), key=lambda t: t.name)


def frontends():
    """The frontend targets, sorted by name."""
    return sorted((t for t in TARGETS.values() if t.is_frontend), key=lambda t: t.name)


def declared_options(target, options):
    """The entries of ``options`` that ``target`` declares (the only ones its context builder receives)."""
    return {o.dest: options[o.dest] for o in target.options if o.dest in (options or {})}


def template_context(framework, project, frontend=None, options=None):
    """Template variables for the ``framework`` target (always includes ``project`` and ``frontend``).

    The special ``file_expansions`` variable maps file name tokens to the list of
    ``(value, extra variables)`` used to render one file per item (e.g. per model), and
    ``path_replacements`` maps folder name tokens to the (possibly nested) path they stand for.
    """
    target = TARGETS[framework]
    context = {'project': project, 'frontend': frontend}
    context.update(target.context(project, **declared_options(target, options)))
    if frontend is not None:
        frontend_target = TARGETS[frontend]
        context.update(frontend_target.context(project, context, **declared_options(frontend_target, options)))
    return context
