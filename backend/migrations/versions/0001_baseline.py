from alembic import op
from pathlib import Path
revision='0001_baseline'; down_revision=None; branch_labels=None; depends_on=None
def upgrade():
    sql=Path(__file__).resolve().parents[1].joinpath('legacy_schema.sql').read_text(encoding='utf-8')
    conn=op.get_bind()
    for statement in sql.split(';'):
        if statement.strip(): conn.exec_driver_sql(statement)
def downgrade():
    for table in ('contact_messages','enquiry_status_history','enquiries','availability','verification_records','trainer_skills','trainer_profiles','trainer_applications','skills','categories','learner_profiles','users'):
        op.execute(f'DROP TABLE IF EXISTS {table}')
