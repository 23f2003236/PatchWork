from alembic import context
from sqlalchemy import create_engine

from service.db import dsn, schema

engine = create_engine(dsn(driver=True))
with engine.begin() as conn:
    conn.exec_driver_sql("SET LOCAL search_path TO " + schema())
    context.configure(connection=conn, version_table_schema=schema())
    with context.begin_transaction():
        context.run_migrations()
engine.dispose()
