from bs4 import BeautifulSoup
from app import auth
from .conftest import login, csrf

def test_live_csp_and_zero_inline_code_on_public_and_admin_routes(app_client):
    app, client = app_client
    paths = ['/', '/explore.html', '/become-a-trainer.html', '/learner-experience.html', '/category.html?c=technology', '/skill.html?id=intro-python', '/admin/login']
    login(client)
    paths += ['/admin/', '/admin/enquiries', '/admin/applications', '/admin/catalog']
    for path in paths:
        response = client.get(path)
        assert response.status_code == 200, path
        csp = response.headers['Content-Security-Policy']
        assert "script-src 'self'" in csp and "style-src 'self'" in csp
        assert 'unsafe-inline' not in csp
        soup = BeautifulSoup(response.data, 'html.parser')
        assert not soup.select('[style]'), path
        assert not [a for tag in soup.find_all(True) for a in tag.attrs if a.lower().startswith('on')], path
        assert not soup.find('style'), path
        assert not [tag for tag in soup.find_all('script') if not tag.get('src') and tag.string and tag.string.strip()], path

def test_login_csrf_and_real_cookie_flags(app_client):
    app, client = app_client
    response = client.post('/admin/login', data={'email':'admin@example.com','password':'a-long-test-password'})
    assert response.status_code == 400
    page = client.get('/admin/login')
    token = BeautifulSoup(page.data, 'html.parser').select_one('input[name=csrf]')['value']
    response = client.post('/admin/login', data={'csrf':token,'email':'admin@example.com','password':'a-long-test-password'})
    assert response.status_code == 302
    cookie = response.headers.get('Set-Cookie','')
    assert 'HttpOnly' in cookie and 'SameSite=Lax' in cookie
    assert 'Secure' not in cookie  # test config explicitly disables Secure

def test_secure_cookie_flag_is_emitted_when_enabled(tmp_path):
    from app import create_app, ROOT
    from app.db import init_db, get_db, seed_catalog
    from app.services import create_admin
    path=str(tmp_path/'secure.db'); app=create_app({'TESTING':True,'SECRET_KEY':'test-secret-key-not-for-production','DATABASE':path,'SESSION_COOKIE_SECURE':True})
    init_db(path)
    with app.app_context(): create_admin(get_db(),'admin@example.com','a-long-test-password')
    client=app.test_client(); page=client.get('/admin/login',base_url='https://localhost')
    token=BeautifulSoup(page.data,'html.parser').select_one('input[name=csrf]')['value']
    response=client.post('/admin/login',base_url='https://localhost',data={'csrf':token,'email':'admin@example.com','password':'a-long-test-password'})
    cookie=response.headers['Set-Cookie']; assert 'HttpOnly' in cookie and 'SameSite=Lax' in cookie and 'Secure' in cookie

def test_expired_session_and_logout_revocation(app_client):
    import time
    app,client=app_client; login(client)
    with client.session_transaction() as session: session['auth_at']=int(time.time())-int(app.permanent_session_lifetime.total_seconds())-5
    assert client.get('/admin/').status_code==302
    login(client); old=client.get_cookie('session').value; token=csrf(client)
    assert client.post('/admin/logout',data={'csrf':token}).status_code==302
    client.set_cookie('session',old)
    assert client.get('/admin/').status_code==302

def test_health_check_and_robots_headers(app_client):
    app,client=app_client
    health=client.get('/healthz'); assert health.status_code==200 and health.json=={'status':'ok','database':'ok'}
    robots=client.get('/robots.txt').get_data(as_text=True)
    for path in ('Disallow: /admin\n','Disallow: /admin/\n','Disallow: /api/admin\n'): assert path in robots
    assert 'Sitemap: https://skillgrah.test/sitemap.xml' in robots

def test_rate_limiter_prunes_expired_keys(app_client,monkeypatch):
    app,client=app_client; auth._hits.clear(); auth._last_prune=0
    auth._hits[('expired','127.0.0.1')].append(1.0)
    monkeypatch.setattr(auth.time,'monotonic',lambda:400.0)
    client.post('/api/contact',json={})
    assert ('expired','127.0.0.1') not in auth._hits

def test_indian_phone_normalization_duplicate_key(app_client):
    app,client=app_client; payload={'skill_id':'intro-python','name':'Asha Verma','format':'home'}
    assert client.post('/api/enquiries',json={**payload,'contact':'9876543210'}).status_code==201
    assert client.post('/api/enquiries',json={**payload,'contact':'+91 98765 43210'}).status_code==409
    assert client.post('/api/enquiries',json={**payload,'contact':'09876543210'}).status_code==409


def test_health_check_returns_503_without_database_details(app_client,monkeypatch):
    app,client=app_client
    import app.db
    def broken(): raise __import__('sqlite3').OperationalError('private path /secret/db')
    monkeypatch.setattr(app.db,'get_db',broken)
    response=client.get('/healthz')
    assert response.status_code==503
    assert response.json=={'status':'unhealthy','database':'unavailable'}
    assert b'/secret/db' not in response.data
