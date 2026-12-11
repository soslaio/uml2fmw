# -*- coding: utf-8 -*-
"""The initial Alembic revision of a FastAPI application: the same tables as ``models.py``, written as operations.

The revision is plain data: it does not import the application (the enumerations are written as their values), so it
does not change when the application code does. Names of constraints and indexes follow the ``NAMING_CONVENTION`` of
``app/database.py``, which is how SQLAlchemy and Alembic name them, so ``alembic check`` finds no differences.
"""

from ...mapping.api import ON_DELETE_SQL
from ...mapping.python import py_literal

#: Longest identifier PostgreSQL accepts. SQLAlchemy shortens longer names made by the naming convention, but only on
#: databases with such a limit (not on SQLite), so the revision shortens them when it runs (``shorten()``).
MAX_IDENTIFIER = 63


def named(name):
    """``op.f('name')``: a name that is already final (the revision shortens it for the database if it is long)."""
    literal = py_literal(name)
    return 'op.f(shorten(%s))' % literal if len(name) > MAX_IDENTIFIER else 'op.f(%s)' % literal


def column_list(columns):
    return '[%s]' % ', '.join(py_literal(c) for c in columns)


class Table:
    """A table of the revision: its columns, constraints, indexes and the tables it needs to exist first."""

    def __init__(self, name):
        self.name = name
        self.columns = []        # sources of sa.Column(...)
        self.primary_key = []    # column names
        self.uniques = []        # column names, one UniqueConstraint each
        self.indexes = []        # (column, unique)
        self.foreign_keys = []   # (column, referred table, referred column, ondelete)
        self.deferred = []       # foreign keys created after all the tables

    # ----------------------------------------------------------------- build
    def add_column(self, name, type_source, nullable=False):
        self.columns.append('sa.Column(%s, %s, nullable=%s)' % (py_literal(name), type_source, nullable))

    def add_foreign_key(self, column, table, referred, ondelete=None):
        self.foreign_keys.append((column, table, referred, ondelete))

    @property
    def required(self):
        """Tables that must exist before this one (a self reference needs none)."""
        return set(table for _, table, _, _ in self.foreign_keys if table != self.name)

    # ---------------------------------------------------------------- sources
    def foreign_key_name(self, column, table):
        return named('fk_%s_%s_%s' % (self.name, column, table))

    def create_source(self):
        """``op.create_table(...)`` and the indexes of the table."""
        items = list(self.columns)
        for column, table, referred, ondelete in self.foreign_keys:
            if (column, table, referred, ondelete) in self.deferred:
                continue
            arguments = [column_list([column]), column_list(['%s.%s' % (table, referred)]),
                         'name=%s' % self.foreign_key_name(column, table)]
            if ondelete:
                arguments.append('ondelete=%s' % py_literal(ondelete))
            items.append('sa.ForeignKeyConstraint(%s)' % ', '.join(arguments))
        key = ', '.join(py_literal(c) for c in self.primary_key)
        items.append('sa.PrimaryKeyConstraint(%s, name=%s)' % (key, named('pk_' + self.name)))
        for column in self.uniques:
            name = named('uq_%s_%s' % (self.name, column))
            items.append('sa.UniqueConstraint(%s, name=%s)' % (py_literal(column), name))
        lines = ['op.create_table(', '    %s,' % py_literal(self.name)]
        lines += ['    %s,' % item for item in items] + [')']
        for column, unique in self.indexes:
            lines.append('op.create_index(%s, %s, %s, unique=%s)' % (named('ix_%s_%s' % (self.name, column)),
                                                                     py_literal(self.name), column_list([column]),
                                                                     unique))
        return lines

    def deferred_sources(self):
        """Foreign keys to tables created later (in batch mode, which SQLite needs to add constraints)."""
        if not self.deferred:
            return []
        lines = ['with op.batch_alter_table(%s, schema=None) as batch_op:' % py_literal(self.name)]
        for column, table, referred, ondelete in self.deferred:
            arguments = [self.foreign_key_name(column, table), py_literal(table), column_list([column]),
                         column_list([referred])]
            if ondelete:
                arguments.append('ondelete=%s' % py_literal(ondelete))
            lines.append('    batch_op.create_foreign_key(%s)' % ', '.join(arguments))
        return lines

    def drop_deferred_sources(self):
        if not self.deferred:
            return []
        lines = ['with op.batch_alter_table(%s, schema=None) as batch_op:' % py_literal(self.name)]
        for column, table, _, _ in self.deferred:
            lines.append("    batch_op.drop_constraint(%s, type_='foreignkey')" % self.foreign_key_name(column, table))
        return lines


def enum_source(field):
    """Source of the column type of an enumeration: its values, as ``models.py`` stores them."""
    values = ', '.join(py_literal(value) for _, value, _ in field.choices.members)
    name = py_literal(field.choices.name.lower())
    return 'sa.Enum(%s, name=%s, native_enum=False, length=%d)' % (values, name, field.choices.max_length)


def type_source(field):
    """Source of the SQLAlchemy type of a plain column (no reference to the application)."""
    return enum_source(field) if field.has_choices else field.sa_type


class InitialMigration:
    """Tables of the initial revision of an application, in the order they can be created."""

    def __init__(self, app):
        self.app = app
        self.tables = self._sorted(self._tables())

    # ---------------------------------------------------------------- tables
    def _tables(self):
        tables = []
        for model in self.app.concrete_models:
            tables.append(self._model_table(model))
            for field in model.table_fields:
                if field.is_many_to_many:
                    tables.append(self._association_table(model, field))
        return tables

    def _model_table(self, model):
        table = Table(model.table_name)
        parent = model.concrete_parent
        if parent is not None:
            table.add_column(model.pk_name, model.pk_sa_type)
            table.add_foreign_key(model.pk_name, parent.table_name, parent.pk_name, 'CASCADE')
            table.primary_key.append(model.pk_name)
        elif model.pk_field is None:
            table.add_column('id', 'sa.Integer()')
            table.primary_key.append('id')
        if model.is_polymorphic and parent is None:
            table.add_column(model.discriminator, 'sa.String(50)')
        for field in model.table_fields:
            if field.is_many_to_many:
                continue
            if field.is_foreign_key:
                self._foreign_key(table, field)
                continue
            name = field.values.get('db_column') or field.name
            table.add_column(name, type_source(field), field.is_nullable)
            unique = bool(field.values.get('unique'))
            if field.is_primary_key or field.is_auto:
                table.primary_key.append(name)
            elif field.values.get('db_index'):
                table.indexes.append((name, unique))  # SQLAlchemy makes one unique index of both
            elif unique:
                table.uniques.append(name)
        return table

    @staticmethod
    def _foreign_key(table, field):
        target = field.target
        table.add_column(field.column_name, target.pk_sa_type, field.is_nullable)
        table.add_foreign_key(field.column_name, target.table_name, target.pk_name,
                              ON_DELETE_SQL.get(field.values.get('on_delete', 'PROTECT')))
        if field.field_class == 'OneToOneField':
            table.uniques.append(field.column_name)
        if field.values.get('db_index'):
            table.indexes.append((field.column_name, False))

    @staticmethod
    def _association_table(model, field):
        name, owner_column, target_column = model.association_table(field)
        target = model if field.is_self_reference else field.target
        table = Table(name)
        for column, entity in ((owner_column, model), (target_column, target)):
            table.add_column(column, entity.pk_sa_type)
            table.add_foreign_key(column, entity.table_name, entity.pk_name, 'CASCADE')
            table.primary_key.append(column)
        return table

    # ----------------------------------------------------------------- order
    @staticmethod
    def _sorted(tables):
        """Tables ordered so that each follows those it references; the foreign keys of a cycle are deferred."""
        pending, ordered, created = list(tables), [], set()
        names = set(t.name for t in tables)
        while pending:
            ready = [t for t in pending if t.required & names <= created]
            table = ready[0] if ready else pending[0]
            if not ready:  # a cycle: create the table first and add its foreign keys to missing tables later
                table.deferred = [fk for fk in table.foreign_keys if fk[1] != table.name and fk[1] not in created]
            pending.remove(table)
            ordered.append(table)
            created.add(table.name)
        return ordered

    # --------------------------------------------------------------- sources
    @property
    def upgrade_lines(self):
        lines = []
        for table in self.tables:
            lines += table.create_source() + ['']
        for table in self.tables:
            lines += table.deferred_sources()
        return lines

    @property
    def downgrade_lines(self):
        lines = []
        for table in reversed(self.tables):
            lines += table.drop_deferred_sources()
        lines += ['op.drop_table(%s)' % py_literal(table.name) for table in reversed(self.tables)]
        return lines
