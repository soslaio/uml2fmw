"""Alembic environment: migrations of the models in app/models.py."""

import warnings
from logging.config import fileConfig

import sqlalchemy as sa
from alembic import context
from alembic.operations import ops

from app import config as app_config
from app import models  # noqa: F401 (registers the tables)
from app.security import models as security_models  # noqa: F401 (users, sessions, audit log)
from app.database import Base, create_db_engine

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata
# Circular foreign keys cannot be sorted; defer_foreign_keys() creates them after their tables.
warnings.filterwarnings('ignore', message='Cannot correctly sort tables', category=sa.exc.SAWarning)


def defer_foreign_keys(context, revision, directives):
    """Create foreign keys after the tables they reference.

    Alembic writes the foreign keys inside ``create_table`` in the order of ``MetaData.sorted_tables``, which
    cannot satisfy circular references (e.g. department.head -> employee, employee.department -> department).
    Foreign keys to tables created later in the same migration are added afterwards (and dropped first on
    downgrade).
    """
    script = directives[0]
    for upgrade_ops, downgrade_ops in zip(script.upgrade_ops_list, script.downgrade_ops_list):
        new_tables = set(op.table_name for op in upgrade_ops.ops if isinstance(op, ops.CreateTableOp))
        created, added, dropped = set(), [], []
        for op in upgrade_ops.ops:
            if not isinstance(op, ops.CreateTableOp):
                continue
            created.add(op.table_name)
            later = [item for item in op.columns if isinstance(item, sa.ForeignKeyConstraint)
                     and item.referred_table.name in new_tables - created]
            if later:
                op.columns = [item for item in op.columns if not any(item is fk for fk in later)]
                for fk in later:
                    added.append(ops.ModifyTableOps(op.table_name, [ops.CreateForeignKeyOp.from_constraint(fk)]))
                    dropped.append(ops.ModifyTableOps(op.table_name, [ops.DropConstraintOp.from_constraint(fk)]))
        upgrade_ops.ops.extend(added)
        downgrade_ops.ops[:0] = dropped


def run_migrations_offline():
    """Generate the SQL without connecting to the database ('alembic upgrade head --sql')."""
    context.configure(url=app_config.DATABASE_URL, target_metadata=target_metadata, literal_binds=True,
                      dialect_opts={'paramstyle': 'named'}, render_as_batch=True,
                      process_revision_directives=defer_foreign_keys)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online():
    engine = create_db_engine(app_config.DATABASE_URL)
    with engine.connect() as connection:
        # Batch mode lets Alembic alter tables on SQLite, which lacks most ALTER TABLE commands.
        context.configure(connection=connection, target_metadata=target_metadata, render_as_batch=True,
                          process_revision_directives=defer_foreign_keys)
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
