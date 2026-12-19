from .conftest import login, csrf

def test_full_trainer_lifecycle_public_allowlist_and_suspension(app_client):
    app,client=app_client
    application={'name':'Ravi Kumar','email':'ravi@example.com','phone':'9876543210','category':'Technology & Computers','skill':'Python','experience':'Five years teaching programming.','consent':True}
    assert client.post('/api/trainer-applications',json=application).status_code==201
    login(client); token=csrf(client)
    assert client.post('/admin/applications/1/review',data={'csrf':token,'notes':'Reviewed application details.'}).status_code==302
    with app.app_context():
        from app.db import get_db
        row=get_db().execute('SELECT status,review_notes FROM trainer_applications WHERE id=1').fetchone()
        assert row['status']=='under_review' and row['review_notes']=='Reviewed application details.'
    assert client.post('/admin/applications/1/decision',data={'csrf':token,'decision':'approved','notes':'Approved after review.'}).status_code==302
    with app.app_context():
        from app.db import get_db
        profile=get_db().execute('SELECT id FROM trainer_profiles WHERE application_id=1').fetchone(); skill=get_db().execute("SELECT id FROM skills WHERE slug='intro-python'").fetchone()
        pid,sid=profile['id'],skill['id']
    assert client.post(f'/admin/trainers/{pid}/profile',data={'csrf':token,'display_name':'Ravi','bio':'Python instructor','city':'Indore','status':'active','public_consent':'on'}).status_code==302
    assert client.post(f'/admin/trainers/{pid}/skills',data={'csrf':token,'skill_id':sid,'format':'online'}).status_code==302
    response=client.get('/api/trainers'); assert response.status_code==200 and len(response.json)==1
    trainer=response.json[0]; assert set(trainer)=={'id','display_name','bio','city','skills'}
    assert 'phone' not in str(trainer).lower() and 'email' not in str(trainer).lower() and 'review_notes' not in str(trainer)
    assert trainer['skills'][0]['formats']==['online']
    assert client.post(f'/admin/trainers/{pid}/profile',data={'csrf':token,'display_name':'Ravi','bio':'Python instructor','city':'Indore','status':'suspended','public_consent':'on'}).status_code==302
    assert client.get('/api/trainers').json==[]

def test_public_trainers_require_consent_and_assignment(app_client):
    app,client=app_client; application={'name':'Ravi Kumar','email':'ravi@example.com','phone':'9876543210','category':'Technology & Computers','skill':'Python','experience':'Five years teaching programming.','consent':True}
    client.post('/api/trainer-applications',json=application); login(client); token=csrf(client)
    client.post('/admin/applications/1/decision',data={'csrf':token,'decision':'approved'})
    assert client.get('/api/trainers').json==[]
