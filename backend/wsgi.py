"""Gunicorn entry point. Configure environment before importing this module."""
from app import create_app

app = create_app()
