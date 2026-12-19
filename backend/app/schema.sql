CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, email TEXT NOT NULL UNIQUE COLLATE NOCASE, password_hash TEXT NOT NULL,
 role TEXT NOT NULL CHECK(role IN('learner','trainer','admin')), is_active INTEGER NOT NULL DEFAULT 1, session_version INTEGER NOT NULL DEFAULT 0,
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS learner_profiles(id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
 full_name TEXT NOT NULL, phone TEXT, area TEXT, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS categories(id INTEGER PRIMARY KEY, slug TEXT NOT NULL UNIQUE, name TEXT NOT NULL UNIQUE, blurb TEXT NOT NULL DEFAULT '',
 sort_order INTEGER NOT NULL DEFAULT 0, is_active INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS skills(id INTEGER PRIMARY KEY, slug TEXT NOT NULL UNIQUE, category_id INTEGER NOT NULL REFERENCES categories(id),
 title TEXT NOT NULL, level TEXT NOT NULL CHECK(level IN('Beginner','Intermediate','Advanced')), formats TEXT NOT NULL DEFAULT '["Home"]',
 summary TEXT NOT NULL DEFAULT '', outcomes TEXT NOT NULL DEFAULT '[]', prerequisites TEXT NOT NULL DEFAULT 'None', duration_hours_min REAL, duration_hours_max REAL,
 status TEXT NOT NULL DEFAULT 'published' CHECK(status IN('published','archived')),
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 CHECK(duration_hours_min IS NULL OR duration_hours_min > 0), CHECK(duration_hours_max IS NULL OR duration_hours_max > 0), CHECK(duration_hours_min IS NULL OR duration_hours_max IS NULL OR duration_hours_max >= duration_hours_min));
CREATE INDEX IF NOT EXISTS ix_skills_cat ON skills(category_id,status);
CREATE TABLE IF NOT EXISTS trainer_applications(id INTEGER PRIMARY KEY, full_name TEXT NOT NULL, email TEXT NOT NULL COLLATE NOCASE, phone TEXT NOT NULL,
 category_id INTEGER REFERENCES categories(id), skill_text TEXT NOT NULL, experience TEXT NOT NULL,
 status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN('pending','under_review','approved','rejected')),
 reviewed_by INTEGER REFERENCES users(id), reviewed_at TEXT, review_notes TEXT,
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE INDEX IF NOT EXISTS ix_apps_status ON trainer_applications(status,created_at);
CREATE TABLE IF NOT EXISTS trainer_profiles(id INTEGER PRIMARY KEY, application_id INTEGER NOT NULL UNIQUE REFERENCES trainer_applications(id),
 user_id INTEGER REFERENCES users(id), full_name TEXT NOT NULL, display_name TEXT NOT NULL DEFAULT '', email TEXT NOT NULL, phone TEXT NOT NULL, bio TEXT NOT NULL DEFAULT '', city TEXT NOT NULL DEFAULT '', public_consent INTEGER NOT NULL DEFAULT 0 CHECK(public_consent IN(0,1)),
 status TEXT NOT NULL DEFAULT 'active' CHECK(status IN('active','suspended')),
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS trainer_skills(id INTEGER PRIMARY KEY, trainer_id INTEGER NOT NULL REFERENCES trainer_profiles(id) ON DELETE CASCADE,
 skill_id INTEGER NOT NULL REFERENCES skills(id), format TEXT NOT NULL CHECK(format IN('at_home','trainer_location','online')), fee_note TEXT,
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, UNIQUE(trainer_id,skill_id,format));
CREATE TABLE IF NOT EXISTS verification_records(id INTEGER PRIMARY KEY, application_id INTEGER NOT NULL REFERENCES trainer_applications(id),
 check_type TEXT NOT NULL, result TEXT NOT NULL CHECK(result IN('pending','passed','failed')), notes TEXT, verified_by INTEGER REFERENCES users(id),
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS availability(id INTEGER PRIMARY KEY, trainer_id INTEGER NOT NULL REFERENCES trainer_profiles(id) ON DELETE CASCADE,
 weekday INTEGER NOT NULL CHECK(weekday BETWEEN 0 AND 6), start_time TEXT NOT NULL, end_time TEXT NOT NULL CHECK(end_time>start_time),
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS enquiries(id INTEGER PRIMARY KEY, ref TEXT NOT NULL UNIQUE, skill_id INTEGER NOT NULL REFERENCES skills(id),
 learner_name TEXT NOT NULL, contact TEXT NOT NULL, contact_key TEXT NOT NULL, preferred_format TEXT NOT NULL CHECK(preferred_format IN('home','online','either')),
 location TEXT, message TEXT, status TEXT NOT NULL DEFAULT 'new' CHECK(status IN('new','contacted','matched','closed')),
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE INDEX IF NOT EXISTS ix_enq_status ON enquiries(status,created_at);
CREATE UNIQUE INDEX IF NOT EXISTS ux_enq_open ON enquiries(skill_id,contact_key) WHERE status IN('new','contacted');
CREATE TABLE IF NOT EXISTS enquiry_status_history(id INTEGER PRIMARY KEY, enquiry_id INTEGER NOT NULL REFERENCES enquiries(id) ON DELETE CASCADE,
 old_status TEXT, new_status TEXT NOT NULL, changed_by INTEGER REFERENCES users(id), note TEXT, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS contact_messages(id INTEGER PRIMARY KEY, name TEXT NOT NULL, email TEXT NOT NULL, message TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
