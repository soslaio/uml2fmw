# -*- coding: utf-8 -*-
"""Spring Boot target: a Java 21 REST API with JPA, Flyway and Spring Security, with an optional React frontend
(see ``docs/frameworks/spring-boot.md``)."""

from ..base import FRAMEWORK, Option, Target, scaffold_path
from .context import template_context

TARGET = Target('spring', FRAMEWORK, template_context, scaffold_path(__file__),
                frontends=('react',), default_frontend='react',
                options=(Option('--java-package', 'java_package', metavar='PACKAGE',
                                help='Java package of the application (default: com.example.<project>).'),))
