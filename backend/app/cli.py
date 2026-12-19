import os,click
from alembic import command
from alembic.config import Config
from .db import get_db,init_db,seed_catalog,HERE
from .services import create_admin
def alembic_config(app):
 cfg=Config(os.path.join(os.path.dirname(HERE),'alembic.ini'));cfg.set_main_option('script_location',os.path.join(os.path.dirname(HERE),'migrations'));os.environ['DATABASE']=app.config['DATABASE'];return cfg
def register(app):
 @app.cli.command('init-db')
 def _init():init_db(app.config['DATABASE']);click.echo('Database initialized without overwriting existing data.')
 @app.cli.command('seed-catalog')
 def _seed():
  ok=seed_catalog(get_db(),os.path.join(os.path.dirname(HERE),'scripts','catalog_seed.json'));click.echo('Catalogue loaded.' if ok else 'Catalogue already has data; unchanged.')
 @app.cli.command('create-admin')
 @click.option('--email',prompt=True)
 @click.password_option()
 def _admin(email,password):
  try:create_admin(get_db(),email,password);click.echo('Admin created.')
  except ValueError as e:raise click.ClickException(str(e))
 @app.cli.command('db-migrate')
 def _migrate():command.upgrade(alembic_config(app),'head');click.echo('Database migrations applied.')
 @app.cli.command('db-status')
 def _status():command.current(alembic_config(app),verbose=True)
