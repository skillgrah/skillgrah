import os
import sqlite3
from pathlib import Path
import pytest
ROOT=Path(__file__).resolve().parents[1]
def test_legacy_baseline_and_migration_preserve_catalogue_rows(tmp_path):
    pytest.importorskip('alembic')
    from alembic import command
    from alembic.config import Config
    db=tmp_path/'legacy.db'; conn=sqlite3.connect(db)
    conn.executescript((ROOT/'migrations/legacy_schema.sql').read_text())
    conn.execute("INSERT INTO categories(id,slug,name,blurb) VALUES(1,'technology','Technology & Computers','test')")
    conn.execute("INSERT INTO skills(id,slug,category_id,title,level) VALUES(1,'legacy-skill',1,'Legacy skill','Beginner')")
    conn.execute("INSERT INTO trainer_applications(id,full_name,email,phone,category_id,skill_text,experience) VALUES(1,'Trainer','trainer@example.com','9876543210',1,'Legacy skill','Long teaching experience')")
    conn.execute("INSERT INTO trainer_profiles(id,application_id,full_name,email,phone) VALUES(1,1,'Trainer','trainer@example.com','9876543210')")
    conn.execute("INSERT INTO trainer_skills(id,trainer_id,skill_id,format) VALUES(1,1,1,'both')")
    conn.execute("INSERT INTO enquiries(id,ref,skill_id,learner_name,contact,contact_key,preferred_format) VALUES(1,'REF123',1,'Learner','09876543210','09876543210','home')")
    conn.commit();conn.close()
    cfg=Config(str(ROOT/'alembic.ini'));cfg.set_main_option('script_location',str(ROOT/'migrations'))
    old=os.environ.get('DATABASE');os.environ['DATABASE']=str(db)
    try:
        command.stamp(cfg,'0001_baseline');command.upgrade(cfg,'head')
        conn=sqlite3.connect(db)
        assert conn.execute("SELECT title FROM skills WHERE slug='legacy-skill'").fetchone()[0]=='Legacy skill'
        columns={r[1] for r in conn.execute('PRAGMA table_info(skills)')}
        assert {'duration_hours_min','duration_hours_max'} <= columns
        assert conn.execute('SELECT version_num FROM alembic_version').fetchone()[0]=='0002_marketplace_completion'
        assert {r[0] for r in conn.execute('SELECT format FROM trainer_skills WHERE trainer_id=1')}=={'at_home','online'}
        assert conn.execute("SELECT contact_key FROM enquiries WHERE ref='REF123'").fetchone()[0]=='+919876543210'
        # Legacy CHECK constraints must survive SQLite batch table rebuilds.
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("UPDATE skills SET level='Expert' WHERE id=1")
        conn.rollback()
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("UPDATE skills SET status='draft' WHERE id=1")
        conn.rollback()
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("UPDATE trainer_profiles SET status='pending' WHERE id=1")
        conn.rollback()
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("INSERT INTO users(email,password_hash,role) VALUES('bad@example.com','x','superadmin')")
        conn.rollback()
        conn.close()
        command.downgrade(cfg,'0001_baseline')
        conn=sqlite3.connect(db)
        columns={r[1] for r in conn.execute('PRAGMA table_info(skills)')}
        assert 'duration_hours_min' not in columns
        assert conn.execute('SELECT format FROM trainer_skills WHERE trainer_id=1').fetchone()[0]=='both'
        assert conn.execute("SELECT contact_key FROM enquiries WHERE ref='REF123'").fetchone()[0]=='09876543210'
        assert conn.execute("SELECT title FROM skills WHERE slug='legacy-skill'").fetchone()[0]=='Legacy skill'
        conn.close()
    finally:
        if old is None:os.environ.pop('DATABASE',None)
        else:os.environ['DATABASE']=old
def test_fresh_schema_enforces_duration_and_trainer_format_constraints(tmp_path):
    db=tmp_path/'fresh.db';conn=sqlite3.connect(db);conn.execute('PRAGMA foreign_keys=ON')
    conn.executescript((ROOT/'app/schema.sql').read_text())
    conn.execute("INSERT INTO categories(slug,name) VALUES('technology','Technology & Computers')")
    cid=conn.execute("SELECT id FROM categories WHERE slug='technology'").fetchone()[0]
    conn.execute("INSERT INTO skills(slug,category_id,title,level) VALUES('test-skill',?,'Test skill','Beginner')",(cid,))
    conn.commit()
    for lo,hi in ((0,None),(10,5)):
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("UPDATE skills SET duration_hours_min=?,duration_hours_max=? WHERE slug='test-skill'",(lo,hi))
        conn.rollback()
    conn.execute("INSERT INTO trainer_applications(full_name,email,phone,category_id,skill_text,experience) VALUES('Trainer','t@example.com','9876543210',?,'Test skill','Teaching experience')",(cid,))
    aid=conn.execute('SELECT id FROM trainer_applications').fetchone()[0]
    conn.execute("INSERT INTO trainer_profiles(application_id,full_name,email,phone) VALUES(?,?,?,?)",(aid,'Trainer','t@example.com','9876543210'))
    pid=conn.execute('SELECT id FROM trainer_profiles').fetchone()[0]
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO trainer_skills(trainer_id,skill_id,format) VALUES(?,1,'unapproved-format')",(pid,))
    conn.close()
