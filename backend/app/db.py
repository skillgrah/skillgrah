import json, os, sqlite3
from flask import g, current_app
HERE = os.path.dirname(os.path.abspath(__file__))
def _read(p):
    with open(p, encoding="utf-8") as f: return f.read()
def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(current_app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys=ON")
    return g.db
def close_db(_=None):
    d = g.pop("db", None)
    if d: d.close()
def init_db(path):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    if os.path.exists(path) and os.path.getsize(path) > 0:
        c=sqlite3.connect(path); names={r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}; c.close()
        if 'users' in names: return False
    c=sqlite3.connect(path); c.execute('PRAGMA foreign_keys=ON'); c.executescript(_read(os.path.join(HERE, "schema.sql"))); c.execute('CREATE TABLE IF NOT EXISTS alembic_version (version_num VARCHAR(32) NOT NULL PRIMARY KEY)'); c.execute('DELETE FROM alembic_version'); c.execute("INSERT INTO alembic_version(version_num) VALUES('0002_marketplace_completion')"); c.commit(); c.close(); return True
def seed_catalog(db, seed_path):
    if db.execute("SELECT COUNT(*) FROM categories").fetchone()[0]: return False
    d = json.loads(_read(seed_path))
    for i, c in enumerate(d["cats"]):
        db.execute("INSERT INTO categories(slug,name,blurb,sort_order) VALUES(?,?,?,?)", (c["slug"], c["name"], c["blurb"], i))
    for s in d["skills"]:
        cid = db.execute("SELECT id FROM categories WHERE slug=?", (s["cat"],)).fetchone()[0]
        db.execute("INSERT INTO skills(slug,category_id,title,level,formats,summary,outcomes,prerequisites) VALUES(?,?,?,?,?,?,?,?)",
                   (s["id"], cid, s["title"], s["level"], json.dumps(s["format"]), s["summary"], json.dumps(s["outcomes"]), s["prereq"]))
    db.commit(); return True
