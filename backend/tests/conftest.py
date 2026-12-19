import os
import pytest
from app import create_app, ROOT, auth
from app.db import init_db, seed_catalog, get_db
from app.services import create_admin

@pytest.fixture
def app_client(tmp_path):
    auth._hits.clear(); auth._last_prune = 0
    db_path = str(tmp_path / "skillgrah-test.db")
    app = create_app({"TESTING": True, "SECRET_KEY": "test-secret-key-not-for-production", "DATABASE": db_path, "SESSION_COOKIE_SECURE": False, "RATE_PER_MIN": 1000, "SITE_URL": "https://skillgrah.test"})
    init_db(db_path)
    with app.app_context():
        seed_catalog(get_db(), os.path.join(ROOT, "scripts", "catalog_seed.json"))
        create_admin(get_db(), "admin@example.com", "a-long-test-password")
    return app, app.test_client()

def login(client):
    client.get('/admin/login')
    with client.session_transaction() as session: token = session['csrf']
    return client.post('/admin/login', data={"csrf": token, "email": "admin@example.com", "password": "a-long-test-password"})

def csrf(client):
    with client.session_transaction() as session: return session['csrf']
