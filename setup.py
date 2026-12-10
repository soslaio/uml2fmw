# -*- coding: utf-8 -*-
"""Installation of the uml2fmw package."""

import os
import re

from setuptools import find_packages, setup

here = os.path.abspath(os.path.dirname(__file__))

with open(os.path.join(here, 'README.md'), encoding='utf-8') as f:
    README = f.read()

with open(os.path.join(here, 'uml2fmw', '__init__.py'), encoding='utf-8') as f:
    VERSION = re.search(r"__version__ = '([^']+)'", f.read()).group(1)

requires = [
    'chameleon>=4.6',
    'Jinja2>=3.1',
    'lxml>=5.0',
    'PyYAML>=6.0.2',
]

# Needed by the tests that run the generated applications (tests/test_examples.py). Tests whose tools are missing
# (Node.js, a JDK, Pyramid, pgserver) are skipped.
tests_require = [
    'pytest',
    # Same range as the Django scaffold (uml2fmw/scaffolds/django/requirements.txt.u2p): the tests must run the
    # generated applications on the Django versions users get. Change both together.
    'django>=4.2,<6.0',
    'dj-database-url',
    'whitenoise',
    'django-axes>=8',
    'argon2-cffi',
    'fastapi',
    'uvicorn',
    'SQLAlchemy>=2.0',
    'alembic',
    'httpx',
    'psycopg[binary]',
]
pyramid_require = [
    'pyramid>=2.0',
    'pyramid_jinja2',
    'pyramid_tm',
    'zope.sqlalchemy',
    'transaction',
    'colanderalchemy',
    'deform',
    'waitress',
    'webtest',
]
# Runs the tests of the generated applications on PostgreSQL too, on an embedded server. pgserver publishes no wheels
# for Python 3.13+: there, point UML2FMW_TEST_POSTGRES_URL at an existing PostgreSQL server instead.
postgres_require = ['pgserver; python_version < "3.13"']

setup(name='py2fmw',
      version=VERSION,
      description='UML to code generator for web frameworks (Django, FastAPI + React, Spring Boot + React, Pyramid)',
      long_description=README,
      long_description_content_type='text/markdown',
      url='http://github.com/soslaio/py2fmw',
      author='soslaio',
      license='GNU GPLv3',
      classifiers=[
          'Programming Language :: Python :: 3',
          'Programming Language :: Python :: 3.12',
          'Programming Language :: Python :: 3.13',
          'Programming Language :: Python :: 3.14',
          'Programming Language :: Python :: 3.15',
          'Framework :: Django',
          'Framework :: FastAPI',
          'Framework :: Pyramid',
          'Programming Language :: Java',
          'Topic :: Software Development :: Code Generators',
          'License :: OSI Approved :: GNU General Public License v3 (GPLv3)',
      ],
      python_requires='>=3.12',
      packages=find_packages(exclude=['tests', 'tests.*']),
      include_package_data=True,
      install_requires=requires,
      extras_require={'testing': tests_require, 'pyramid': pyramid_require, 'postgres': postgres_require},
      entry_points={
          'console_scripts': [
              'uml2fmw = uml2fmw.cli:main',
          ],
      },
      zip_safe=False)
