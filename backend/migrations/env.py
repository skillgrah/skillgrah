from alembic import context
from sqlalchemy import engine_from_config, pool
import os
config=context.config
url=os.environ.get('DATABASE_URL')
if not url:
    db=os.environ.get('DATABASE',os.path.join(os.path.dirname(os.path.dirname(__file__)),'instance','skillgrah.db'))
    url='sqlite:///'+os.path.abspath(db)
config.set_main_option('sqlalchemy.url',url.replace('%','%%'))
def run_migrations_offline():
    context.configure(url=config.get_main_option('sqlalchemy.url'),literal_binds=True,dialect_opts={'paramstyle':'named'},render_as_batch=True)
    with context.begin_transaction(): context.run_migrations()
def run_migrations_online():
    connectable=engine_from_config(config.get_section(config.config_ini_section),prefix='sqlalchemy.',poolclass=pool.NullPool)
    with connectable.connect() as connection:
        context.configure(connection=connection,render_as_batch=True)
        with context.begin_transaction(): context.run_migrations()
if context.is_offline_mode(): run_migrations_offline()
else: run_migrations_online()
