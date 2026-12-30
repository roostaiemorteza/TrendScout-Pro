from alembic import context
from trendscout_pro.backend.app.database import Base, make_engine

target_metadata = Base.metadata


def run_migrations_offline():
    raise RuntimeError("Offline migrations are not supported; configure a local SQLite database.")


def run_migrations_online():
    engine = make_engine()
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
