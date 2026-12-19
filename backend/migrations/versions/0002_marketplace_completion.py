from alembic import op
import sqlalchemy as sa
import re
revision='0002_marketplace_completion'; down_revision='0001_baseline'; branch_labels=None; depends_on=None
def upgrade():
    # Normalize legacy enquiry contact keys before new submissions use canonical Indian mobile keys.
    bind=op.get_bind()
    rows=bind.exec_driver_sql("SELECT id,skill_id,contact_key,status FROM enquiries").mappings().all()
    seen={}
    for row in rows:
        old=str(row['contact_key'] or '').strip()
        if '@' in old:
            key=old.lower()
        else:
            digits=re.sub(r"\D",'',old)
            if len(digits)==11 and digits.startswith('0'): digits=digits[1:]
            if len(digits)==12 and digits.startswith('91'): digits=digits[2:]
            key='+91'+digits if len(digits)==10 and digits[0] in '6789' else old
        if row['status'] in ('new','contacted'):
            pair=(row['skill_id'],key)
            if pair in seen and seen[pair]!=row['id']:
                raise RuntimeError('Cannot safely normalize enquiry contact keys: duplicate open enquiries collide. Resolve duplicates manually, then rerun the migration.')
            seen[pair]=row['id']
        if key!=old: bind.exec_driver_sql('UPDATE enquiries SET contact_key=? WHERE id=?',(key,row['id']))
    # SQLite batch table rebuilds must explicitly retain legacy CHECK constraints.
    # The legacy schema declares these constraints without names, so Alembic cannot
    # carry them through reflection unless they are supplied in table_args.
    with op.batch_alter_table('users', table_args=(
        sa.CheckConstraint("role IN ('learner','trainer','admin')", name='ck_users_role'),
    )) as b: b.add_column(sa.Column('session_version',sa.Integer(),nullable=False,server_default='0'))
    with op.batch_alter_table('skills', table_args=(
        sa.CheckConstraint("level IN ('Beginner','Intermediate','Advanced')", name='ck_skills_level'),
        sa.CheckConstraint("status IN ('published','archived')", name='ck_skills_status'),
    )) as b:
        b.add_column(sa.Column('duration_hours_min',sa.Float(),nullable=True))
        b.add_column(sa.Column('duration_hours_max',sa.Float(),nullable=True))
        b.create_check_constraint('ck_skills_duration_min','duration_hours_min IS NULL OR duration_hours_min > 0')
        b.create_check_constraint('ck_skills_duration_max','duration_hours_max IS NULL OR duration_hours_max > 0')
        b.create_check_constraint('ck_skills_duration_range','duration_hours_min IS NULL OR duration_hours_max IS NULL OR duration_hours_max >= duration_hours_min')
    with op.batch_alter_table('trainer_profiles', table_args=(
        sa.CheckConstraint("status IN ('active','suspended')", name='ck_trainer_profiles_status'),
    )) as b:
        b.add_column(sa.Column('display_name',sa.Text(),nullable=False,server_default=''))
        b.add_column(sa.Column('public_consent',sa.Integer(),nullable=False,server_default='0'))
        b.add_column(sa.Column('city',sa.Text(),nullable=False,server_default=''))
        b.create_check_constraint('ck_trainer_profiles_public_consent','public_consent IN (0,1)')
    op.execute("UPDATE trainer_profiles SET display_name=full_name WHERE display_name=''")
    # Rebuild the relationship table to replace the legacy format CHECK constraint safely.
    op.execute("ALTER TABLE trainer_skills RENAME TO trainer_skills_legacy")
    op.execute("CREATE TABLE trainer_skills (id INTEGER PRIMARY KEY, trainer_id INTEGER NOT NULL REFERENCES trainer_profiles(id) ON DELETE CASCADE, skill_id INTEGER NOT NULL REFERENCES skills(id), format TEXT NOT NULL CHECK(format IN ('at_home','trainer_location','online')), fee_note TEXT, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, UNIQUE(trainer_id,skill_id,format))")
    op.execute("INSERT INTO trainer_skills(id,trainer_id,skill_id,format,fee_note,created_at) SELECT id,trainer_id,skill_id,CASE format WHEN 'home' THEN 'at_home' WHEN 'both' THEN 'at_home' ELSE 'online' END,fee_note,created_at FROM trainer_skills_legacy")
    op.execute("INSERT INTO trainer_skills(trainer_id,skill_id,format,fee_note,created_at) SELECT trainer_id,skill_id,'online',fee_note,created_at FROM trainer_skills_legacy WHERE format='both'")
    op.execute("DROP TABLE trainer_skills_legacy")

def downgrade():
    # Restore the legacy key algorithm from each stored contact value.
    bind=op.get_bind()
    for row in bind.exec_driver_sql('SELECT id,contact FROM enquiries').mappings().all():
        contact=str(row['contact'] or '').strip()
        if '@' in contact and re.match(r'^[^@\s]{1,64}@[^@\s]+\.[^@\s]+$',contact): key=contact.lower()
        else: key=re.sub(r'\D','',contact)
        bind.exec_driver_sql('UPDATE enquiries SET contact_key=? WHERE id=?',(key,row['id']))
    bind=op.get_bind()
    unsupported=bind.exec_driver_sql("SELECT COUNT(*) FROM trainer_skills WHERE format='trainer_location'").scalar()
    if unsupported: raise RuntimeError('Cannot downgrade: trainer_location has no equivalent in the legacy format model.')
    populated=bind.exec_driver_sql("SELECT (SELECT COUNT(*) FROM trainer_profiles WHERE city<>'' OR public_consent<>0 OR (display_name<>'' AND display_name<>full_name)) + (SELECT COUNT(*) FROM skills WHERE duration_hours_min IS NOT NULL OR duration_hours_max IS NOT NULL)").scalar()
    if populated: raise RuntimeError('Cannot downgrade: new trainer publication or duration data would be lost. Export or clear those values deliberately before retrying.')
    op.execute("ALTER TABLE trainer_skills RENAME TO trainer_skills_new")
    op.execute("CREATE TABLE trainer_skills (id INTEGER PRIMARY KEY, trainer_id INTEGER NOT NULL REFERENCES trainer_profiles(id) ON DELETE CASCADE, skill_id INTEGER NOT NULL REFERENCES skills(id), format TEXT NOT NULL CHECK(format IN('home','online','both')), fee_note TEXT, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, UNIQUE(trainer_id,skill_id))")
    op.execute("INSERT INTO trainer_skills(trainer_id,skill_id,format,fee_note,created_at) SELECT trainer_id,skill_id,CASE WHEN SUM(CASE WHEN format='at_home' THEN 1 ELSE 0 END)>0 AND SUM(CASE WHEN format='online' THEN 1 ELSE 0 END)>0 THEN 'both' WHEN SUM(CASE WHEN format='at_home' THEN 1 ELSE 0 END)>0 THEN 'home' ELSE 'online' END,MAX(fee_note),MIN(created_at) FROM trainer_skills_new GROUP BY trainer_id,skill_id")
    op.execute("DROP TABLE trainer_skills_new")
    with op.batch_alter_table('trainer_profiles', table_args=(
        sa.CheckConstraint("status IN ('active','suspended')", name='ck_trainer_profiles_status'),
    )) as b:
        b.drop_constraint('ck_trainer_profiles_public_consent',type_='check'); b.drop_column('city'); b.drop_column('public_consent'); b.drop_column('display_name')
    with op.batch_alter_table('skills') as b:
        b.drop_constraint('ck_skills_duration_range',type_='check'); b.drop_constraint('ck_skills_duration_max',type_='check'); b.drop_constraint('ck_skills_duration_min',type_='check')
        b.drop_column('duration_hours_max'); b.drop_column('duration_hours_min')
    with op.batch_alter_table('users') as b: b.drop_column('session_version')
