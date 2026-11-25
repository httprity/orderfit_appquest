import os

from alembic import context
from sqlalchemy import create_engine, pool

migration_url = os.environ["ORDERFIT_MOBILE_MIGRATION_URL"]

if context.is_offline_mode():
    context.configure(url=migration_url)
    with context.begin_transaction():
        context.run_migrations()
else:
    engine = create_engine(migration_url, poolclass=pool.NullPool)
    try:
        with engine.connect() as connection:
            context.configure(connection=connection)
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()
