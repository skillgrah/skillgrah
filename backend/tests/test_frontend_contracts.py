from bs4 import BeautifulSoup

def _tags(response): return BeautifulSoup(response.data,'html.parser')

def test_server_side_seo_valid_and_invalid_slugs_without_duplicate_metadata(app_client):
    app,client=app_client
    for path,expected in [('/category.html?c=technology','Technology & Computers'),('/skill.html?id=intro-python','Python')]:
        response=client.get(path); assert response.status_code==200; soup=_tags(response)
        assert expected in soup.title.get_text()
        assert len(soup.select('meta[name="description"]'))==1
        assert len(soup.select('meta[property="og:title"]'))==1
        assert len(soup.select('meta[property="og:description"]'))==1
        assert len(soup.select('link[rel="canonical"]'))==1
        assert not soup.select('meta[name="robots"][content*="noindex"]')
    for path in ('/category.html?c=missing','/skill.html?id=missing'):
        soup=_tags(client.get(path)); assert len(soup.select('meta[name="robots"][content*="noindex"]'))==1
        assert len(soup.select('link[rel="canonical"]'))==1

def test_dynamic_sitemap_and_single_robots_source(app_client):
    app,client=app_client
    with app.app_context():
        from app.db import get_db
        db=get_db();db.execute("UPDATE skills SET status='archived' WHERE slug='intro-python'");db.commit()
    sitemap=client.get('/sitemap.xml').get_data(as_text=True)
    assert 'https://skillgrah.test/' in sitemap
    assert 'category.html?c=technology' in sitemap
    assert 'skill.html?id=intro-python' not in sitemap
    assert client.get('/robots.txt').status_code==200
    assert client.get('/sitemap.xml').mimetype=='application/xml'

def test_static_html_accessibility_basics(app_client):
    app,client=app_client
    for path in ('/','/explore.html','/become-a-trainer.html','/learner-experience.html','/about.html','/contact.html','/privacy.html','/terms.html','/category.html?c=technology','/skill.html?id=intro-python'):
        soup=_tags(client.get(path))
        assert len(soup.find_all('h1'))==1, path
        for field in soup.select('input:not([type=hidden]),select,textarea'):
            if field.find_parent('label'): continue
            assert field.get('id') and soup.find('label',attrs={'for':field['id']}), (path,field)
    for path in ('/explore.html','/learner-experience.html','/contact.html'):
        soup=_tags(client.get(path)); assert soup.select('[aria-live="polite"]'), path


def test_database_metadata_is_autoescaped(app_client):
    app,client=app_client
    with app.app_context():
        from app.db import get_db
        get_db().execute("UPDATE categories SET name=? WHERE slug='technology'",('<script>alert(1)</script>',));get_db().commit()
    response=client.get('/category.html?c=technology')
    assert b'&lt;script&gt;alert(1)&lt;/script&gt;' in response.data
    assert b'<script>alert(1)</script>' not in response.data


def test_admin_rendered_pages_have_single_h1_and_labelled_controls(app_client):
    from .conftest import login
    app,client=app_client
    paths=['/admin/login']
    login(client);paths += ['/admin/','/admin/enquiries','/admin/applications','/admin/catalog']
    for path in paths:
        soup=_tags(client.get(path))
        assert len(soup.find_all('h1'))==1, path
        for field in soup.select('input:not([type=hidden]),select,textarea'):
            if field.find_parent('label'): continue
            assert field.get('id') and soup.find('label',attrs={'for':field['id']}), (path,field)


def test_design_token_contrast_pairs_meet_wcag_aa():
    from pathlib import Path
    import re
    css=(Path(__file__).resolve().parents[1]/'assets/style.css').read_text()
    tokens=dict(re.findall(r'(--[a-z0-9-]+):(#(?:[0-9a-fA-F]{6}|[0-9a-fA-F]{3}))',css))
    def luminance(color):
        color=color.lstrip('#')
        if len(color)==3: color=''.join(ch*2 for ch in color)
        rgb=[int(color[i:i+2],16)/255 for i in (0,2,4)]
        rgb=[v/12.92 if v<=0.04045 else ((v+0.055)/1.055)**2.4 for v in rgb]
        return .2126*rgb[0]+.7152*rgb[1]+.0722*rgb[2]
    pairs=[('--ink','--paper'),('--muted','--paper'),('--accent','--paper'),('--surface','--accent'),('--success','--surface'),('--danger','--surface'),('--focus','--paper')]
    for foreground,background in pairs:
        assert foreground in tokens and background in tokens
        a,b=luminance(tokens[foreground]),luminance(tokens[background])
        assert (max(a,b)+.05)/(min(a,b)+.05)>=4.5,(foreground,background)


def test_brand_assets_and_install_metadata_are_present():
    import json
    from pathlib import Path
    from bs4 import BeautifulSoup
    root=Path(__file__).resolve().parents[1]
    manifest=json.loads((root/'assets/site.webmanifest').read_text())
    assert manifest['name'].startswith('Skillgrah')
    for icon in manifest['icons']:
        assert (root/icon['src'].lstrip('/')).is_file()
    for asset in (
        'assets/favicon.svg',
        'assets/brand/skillgrah-horizontal.png',
        'assets/brand/skillgrah-emblem.webp',
        'assets/brand/skillgrah-app-icon-180.png',
        'assets/brand/skillgrah-app-icon-192.png',
        'assets/brand/skillgrah-app-icon-512.png',
    ):
        assert (root/asset).is_file(),asset
    pages=list(root.glob('*.html'))+list((root/'app/templates').glob('*.html'))
    for page in pages:
        soup=BeautifulSoup(page.read_text(),'html.parser')
        if not soup.head:
            continue
        manifest_link=soup.find('link',rel='manifest')
        touch=soup.find('link',rel='apple-touch-icon')
        assert manifest_link,page
        assert touch,page
        assert (root/manifest_link['href'].lstrip('/')).is_file(),page
        assert (root/touch['href'].lstrip('/')).is_file(),page
