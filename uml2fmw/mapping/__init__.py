# -*- coding: utf-8 -*-
"""Framework-independent decisions taken from the UML model.

``schema`` holds the relational decisions (tables, fields, keys, names), ``security`` the roles and permissions and
``api`` the REST API contract shared by FastAPI, Spring Boot and the React frontend. The targets
(:mod:`uml2fmw.targets`) only translate them into their own syntax and never depend on each other.
"""
