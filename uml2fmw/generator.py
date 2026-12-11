# -*- coding: utf-8 -*-
"""Code generator.

Copies the scaffold of the chosen framework (the ``scaffold`` folder of its target in
``uml2fmw/targets``) to the output directory and renders its templates (``*.u2p`` files, Chameleon
page templates) with the project read from the UML model.
"""

import logging
import os
import re
import shutil
import stat

from chameleon import PageTemplate

from .models.project import Project
from .targets import TARGETS, frameworks, frontends, template_context
from .utils import MAX_PACKAGE_LENGTH, PACKAGE_DIR, check_package_name, read_yaml, short_dir, snake_case

logger = logging.getLogger(__name__)

CONFIG_FILE = os.path.join(PACKAGE_DIR, 'config.yml')
IGNORED_FILES = shutil.ignore_patterns('.DS_Store', '__pycache__', '*.pyc', '*.pyo')
# File written in every generated application; only folders containing it are overwritten.
MARKER_FILE = '.uml2fmw'
#: Generated files that must be executable.
EXECUTABLE_FILES = frozenset(['mvnw'])


class GeneratorError(Exception):
    """Invalid generator configuration or arguments."""


def available_frameworks():
    """Names of the frameworks that can be generated."""
    return [target.name for target in frameworks()]


def available_frontends():
    """Names of the frontends that can be generated (plus 'none')."""
    return [target.name for target in frontends()] + ['none']


class Generator(object):
    """Generates the application of a framework (and, optionally, a frontend) from a UML model."""

    def __init__(self, model_file, framework=None, output_dir='generated', config_file=CONFIG_FILE, force=False,
                 frontend=None, options=None, diagram=None, name=None):
        self.model_file = model_file
        self.diagram = diagram  # class diagram of a Markdown model (position or title)
        self.force = force
        self.options = dict(options or {})  # framework options, e.g. {'java_package': 'com.acme.shop'}
        self.config = read_yaml(config_file)
        self.framework = framework or self.config.get('default_framework', 'django')
        self.target = TARGETS.get(self.framework)
        if self.target is None or not self.target.is_framework:
            raise GeneratorError('Unknown framework "%s". Available: %s.'
                                 % (self.framework, ', '.join(available_frameworks())))
        self.frontend = self._frontend(self.target, frontend)
        self._check_options()
        self.output_dir = os.path.abspath(output_dir)
        self.project = Project.from_file(model_file, diagram=diagram)
        self._choose_name(name)

    @property
    def has_chosen_name(self):
        """Whether the name of the project was chosen (command line or model) instead of derived from the model."""
        return bool(self.project.package_name)

    def _choose_name(self, name):
        """Name of the generated project: ``name`` (command line), else the ``package`` tagged value of the model."""
        source = 'The project name'
        if not name:
            name = self.project.tagged_values.value('package')
            source = 'The "package" of the model'
        if not name:
            derived = snake_case(self.project.name)
            if derived and self.project.package != derived and len(derived) > MAX_PACKAGE_LENGTH:
                logger.info('"%s" is too long for the name of a project: using "%s" (choose another with --name or '
                            'the "package" of the model).', derived, self.project.package)
            return
        reason = check_package_name(name)
        if reason:
            raise GeneratorError('%s "%s" is not accepted: %s.' % (source, name, reason))
        self.project.package_name = name

    def choose_name(self, name):
        """Choose the name of the project after reading the model (e.g. the answer to the question of the CLI)."""
        self._choose_name(name)

    def _frontend(self, target, frontend):
        if frontend is None:
            return target.default_frontend
        if frontend == 'none':
            return None
        if frontend not in target.frontends:
            raise GeneratorError('The %s scaffold does not support the "%s" frontend. Available: %s.'
                                 % (self.framework, frontend, ', '.join(target.frontends + ('none',))
                                    if target.frontends else 'none'))
        return frontend

    def _check_options(self):
        """Fail unless every option given (and not None) is declared by the framework or frontend being generated."""
        selected = [self.target] + ([TARGETS[self.frontend]] if self.frontend else [])
        accepted = {option.dest for target in selected for option in target.options}
        declared = {option.dest: (target, option) for target in TARGETS.values() for option in target.options}
        for name, value in self.options.items():
            if value is None or name in accepted:
                continue
            if name in declared:
                owner, option = declared[name]
                raise GeneratorError('Option %s only applies to the %s %s, which is not being generated (selected: %s).'
                                     % (option.flag, owner.name, owner.kind, ', '.join(t.name for t in selected)))
            raise GeneratorError('Unknown option "%s" for %s. Available: %s.' % (
                name, self.framework, ', '.join(o.flag for t in selected for o in t.options) or 'none'))

    @property
    def destination(self):
        """Folder of the generated application."""
        return os.path.join(self.output_dir, self.project.package)

    def _copy_scaffolds(self, to_folder):
        logger.info('Copying "%s" scaffold to "%s"', self.target.name, short_dir(to_folder))
        shutil.copytree(self.target.scaffold, to_folder, ignore=IGNORED_FILES)
        if self.frontend:
            frontend = TARGETS[self.frontend]
            frontend_folder = os.path.join(to_folder, frontend.frontend_folder)
            logger.info('Copying "%s" scaffold to "%s"', frontend.name, short_dir(frontend_folder))
            shutil.copytree(frontend.scaffold, frontend_folder, ignore=IGNORED_FILES, dirs_exist_ok=True)

    @staticmethod
    def _replace_paths(folder, replacements):
        """Rename placeholder folders to (possibly nested) paths: '+javapath+' -> 'com/example/shop'."""
        for root, dirs, _ in os.walk(folder, topdown=False):
            for name in dirs:
                if name in replacements:
                    _move_contents(os.path.join(root, name), os.path.join(root, *replacements[name].split('/')))

    def generate(self):
        """Generate the application. Returns a dict {generated file path: code}."""
        to_folder = self.destination
        engines = self.config.get('template_engines', {'u2p': 'chameleon'})
        placeholder = self.config.get('package_placeholder', '+package+')

        if os.path.exists(to_folder):
            if not (self.force or os.path.exists(os.path.join(to_folder, MARKER_FILE))):
                raise GeneratorError('"%s" already exists and was not generated by uml2fmw. Remove it, choose '
                                     'another output directory or use --force to overwrite it.' % to_folder)
            logger.info('Removing folder "%s"', short_dir(to_folder))
            shutil.rmtree(to_folder)
        self._copy_scaffolds(to_folder)

        # Rename the placeholder folders to the package name (deepest first).
        for root, dirs, _ in os.walk(to_folder, topdown=False):
            for name in dirs:
                if name == placeholder:
                    os.rename(os.path.join(root, name), os.path.join(root, self.project.package))

        context = template_context(self.framework, self.project, frontend=self.frontend, options=self.options)
        expansions = context.pop('file_expansions', {})
        self._replace_paths(to_folder, context.pop('path_replacements', {}))
        templates = sorted((os.path.join(root, name), engines[name.rsplit('.', 1)[1]])
                           for root, _, files in os.walk(to_folder) for name in files
                           if '.' in name and name.rsplit('.', 1)[1] in engines)

        genfiles_and_codes = {}
        logger.info('Rendering templates.')
        for template_file, engine in templates:
            generated_file = template_file.rsplit('.', 1)[0]
            template = Template(template_file, engine)
            token = next((t for t in expansions if t in os.path.basename(generated_file)), None)
            if token is None:
                targets = [(generated_file, {})]
            else:  # One file per item, e.g. '+model+.py' -> 'book.py', 'author.py'...
                directory, name = os.path.split(generated_file)
                targets = [(os.path.join(directory, name.replace(token, value)), extra)
                           for value, extra in expansions[token]]
            for path, extra in targets:
                code = template.render(**dict(context, **extra))
                code = tidy_code(path, code)
                with open(path, 'w', encoding='utf-8', newline='\n') as stream:
                    stream.write(code)
                genfiles_and_codes[path] = code
            os.remove(template_file)
        logger.info('Templates rendered successfully.')

        # Scripts must stay executable even when the package was installed without file modes (e.g. from a zip).
        for root, _, files in os.walk(to_folder):
            for name in files:
                if name in EXECUTABLE_FILES:
                    path = os.path.join(root, name)
                    os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

        with open(os.path.join(to_folder, MARKER_FILE), 'w', encoding='utf-8') as stream:
            stream.write('# Generated by uml2fmw. This folder is deleted when the code is generated again.\n'
                         'framework: %s\nfrontend: %s\nmodel: %s\n'
                         % (self.framework, self.frontend or 'none', os.path.abspath(self.model_file)))
        return genfiles_and_codes


def _move_contents(source, destination):
    os.makedirs(destination, exist_ok=True)
    for name in os.listdir(source):
        shutil.move(os.path.join(source, name), os.path.join(destination, name))
    os.rmdir(source)


def jinja_environment():
    """Jinja2 environment for code generation.

    The delimiters don't clash with Python, TypeScript/JSX or HTML: ``[[ expression ]]``,
    ``[% statement %]`` and ``[# comment #]``. Undefined variables are errors.
    """
    import jinja2
    return jinja2.Environment(
        block_start_string='[%', block_end_string='%]',
        variable_start_string='[[', variable_end_string=']]',
        comment_start_string='[#', comment_end_string='#]',
        trim_blocks=True, lstrip_blocks=True, keep_trailing_newline=True,
        undefined=jinja2.StrictUndefined, autoescape=False)


class Template(object):
    """A scaffold template, rendered with Chameleon (``*.u2p``) or Jinja2 (``*.j2``)."""

    def __init__(self, template, engine='chameleon'):
        self.__template = template
        self.engine = engine

    def render(self, **context):
        """Render the template with the given variables (``project`` and the framework helpers)."""
        logger.debug('Rendering "%s"', short_dir(self.__template, PACKAGE_DIR))
        with open(self.__template, encoding='utf-8') as stream:
            source = stream.read()
        if self.engine == 'jinja2':
            return jinja_environment().from_string(source).render(**context)
        return PageTemplate(source)(**context)


def tidy_python(code):
    """Remove trailing whitespace and runs of more than two blank lines left by the templates."""
    lines = [line.rstrip() for line in code.splitlines()]
    text = '\n'.join(lines).strip('\n') + '\n'
    return re.sub(r'\n{4,}', '\n\n\n', text)


def tidy_code(path, code):
    """Clean the whitespace of generated source files."""
    if path.endswith('.py'):
        return tidy_python(code)
    if path.endswith(('.ts', '.tsx', '.css', '.json')):
        lines = [line.rstrip() for line in code.splitlines()]
        return re.sub(r'\n{3,}', '\n\n', '\n'.join(lines).strip('\n')) + '\n'
    return code
