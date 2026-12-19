import os, re, tempfile, unittest, json
from app import create_app, ROOT, auth
from app.db import init_db, seed_catalog, get_db
from app.services import create_admin
PW = "a-long-test-password"
ENQ = {"skill_id": "intro-python", "name": "Asha Verma", "contact": "asha@example.com", "format": "home", "location": "Indore"}
APP = {"name": "Ravi Kumar", "email": "ravi@example.com", "phone": "9876543210", "category": "Technology & Computers", "skill": "Python", "experience": "Five years teaching programming.", "consent": True}
class T(unittest.TestCase):
    def setUp(self):
        auth._hits.clear(); self.d = tempfile.TemporaryDirectory(); p = os.path.join(self.d.name, "t.db")
        self.app = create_app({"TESTING": True, "SECRET_KEY": "t", "DATABASE": p, "SESSION_COOKIE_SECURE": False, "RATE_PER_MIN": 1000})
        init_db(p)
        with self.app.app_context():
            seed_catalog(get_db(), os.path.join(ROOT, "scripts", "catalog_seed.json")); create_admin(get_db(), "admin@example.com", PW)
        self.c = self.app.test_client()
    def tearDown(self): self.d.cleanup()
    def q(self, sql, a=()):
        with self.app.app_context(): return get_db().execute(sql, a).fetchall()
    def login(self, c=None, pw=PW):
        c = c or self.c; c.get("/admin/login")
        with c.session_transaction() as s: tok = s["csrf"]
        return c.post("/admin/login", data={"csrf": tok, "email": "admin@example.com", "password": pw})
    def tok(self):
        with self.c.session_transaction() as s: return s["csrf"]
    def test_db_init(self):
        names = {r[0] for r in self.q("SELECT name FROM sqlite_master WHERE type='table'")}
        for t in ("users", "enquiries", "trainer_applications", "trainer_profiles", "verification_records", "availability", "enquiry_status_history", "trainer_skills", "learner_profiles"): self.assertIn(t, names)
        self.assertEqual(self.q("SELECT COUNT(*) FROM trainer_profiles")[0][0], 0)
    def test_catalog(self):
        self.assertEqual(len(self.c.get("/api/categories").json), 7)
        self.assertEqual(self.c.get("/api/skills?category=finance").json[0]["cat"], "finance")
        self.assertEqual(self.c.get("/api/skills/intro-python").status_code, 200); self.assertEqual(self.c.get("/api/skills/nope").status_code, 404)
        self.assertEqual(self.c.get("/assets/data.js").status_code, 404)
    def test_enquiry_ok_and_status(self):
        r = self.c.post("/api/enquiries", json=ENQ); self.assertEqual(r.status_code, 201); self.assertIn("not a booking", r.json["message"])
        ref = r.json["reference"]
        self.assertEqual(self.c.post(f"/api/enquiries/{ref}/status", json={"contact":"asha@example.com"}).json["status"], "new")
        self.assertEqual(self.c.post(f"/api/enquiries/{ref}/status", json={"contact":"other@example.com"}).status_code, 404)
    def test_enquiry_invalid_and_duplicate(self):
        self.assertEqual(self.c.post("/api/enquiries", json={**ENQ, "contact": "abc"}).status_code, 400)
        self.assertEqual(self.c.post("/api/enquiries", json={**ENQ, "skill_id": "zzz"}).status_code, 400)
        self.assertEqual(self.c.post("/api/enquiries", data="x").status_code, 400)
        self.assertEqual(self.c.post("/api/enquiries", json=ENQ).status_code, 201)
        self.assertEqual(self.c.post("/api/enquiries", json=ENQ).status_code, 409)
        self.assertEqual(self.q("SELECT COUNT(*) FROM enquiries")[0][0], 1)
    def test_sql_injection_is_inert(self):
        self.assertEqual(self.c.post("/api/enquiries", json={**ENQ, "name": "x'); DROP TABLE users;--"}).status_code, 201)
        self.assertEqual(self.q("SELECT COUNT(*) FROM users")[0][0], 1)
    def test_application_ok_invalid_duplicate(self):
        self.assertEqual(self.c.post("/api/trainer-applications", json=APP).status_code, 201)
        self.assertEqual(self.q("SELECT status FROM trainer_applications")[0][0], "pending")
        self.assertEqual(self.q("SELECT COUNT(*) FROM trainer_profiles")[0][0], 0)
        self.assertEqual(self.c.post("/api/trainer-applications", json=APP).status_code, 409)
        self.assertEqual(self.c.post("/api/trainer-applications", json={**APP, "email": "bad", "consent": False}).status_code, 400)
    def test_contact_stored(self):
        self.assertEqual(self.c.post("/api/contact", json={"name": "Meera", "email": "m@example.com", "message": "Hello team"}).status_code, 201)
        self.assertEqual(self.c.post("/api/contact", json={"name": "M"}).status_code, 400)
    def test_rate_limit(self):
        self.app.config["RATE_PER_MIN"] = 2
        codes = [self.c.post("/api/contact", json={}).status_code for _ in range(3)]
        self.assertEqual(codes, [400, 400, 429])
    def test_unauthorized_admin(self):
        for u in ("/admin/", "/admin/enquiries", "/admin/applications", "/admin/catalog", "/admin/applications/1"):
            r = self.c.get(u); self.assertEqual(r.status_code, 302); self.assertIn("/admin/login", r.headers["Location"])
        self.assertEqual(self.c.post("/admin/applications/1/decision", data={"decision": "approved"}).status_code, 302)
    def test_admin_login(self):
        self.assertEqual(self.login(pw="wrong-password-xx").status_code, 200)
        self.assertEqual(self.c.get("/admin/").status_code, 302)
        r = self.login(); self.assertEqual(r.status_code, 302); self.assertEqual(self.c.get("/admin/").status_code, 200)
    def test_login_requires_csrf(self):
        self.assertEqual(self.c.post("/admin/login", data={"email": "admin@example.com", "password": PW}).status_code, 400)
    def test_approve_and_reject(self):
        self.c.post("/api/trainer-applications", json=APP); self.c.post("/api/trainer-applications", json={**APP, "email": "b@example.com"})
        self.login(); t = self.tok()
        self.assertEqual(self.c.post("/admin/applications/1/decision", data={"decision": "approved"}).status_code, 400)  # CSRF
        self.assertEqual(self.c.post("/admin/applications/1/decision", data={"csrf": t, "decision": "approved", "notes": "ok"}).status_code, 302)
        self.assertEqual(self.q("SELECT status FROM trainer_applications WHERE id=1")[0][0], "approved")
        self.assertEqual(self.q("SELECT COUNT(*) FROM trainer_profiles")[0][0], 1)
        self.c.post("/admin/applications/1/decision", data={"csrf": t, "decision": "rejected"})
        self.assertEqual(self.q("SELECT status FROM trainer_applications WHERE id=1")[0][0], "approved")
        self.c.post("/admin/applications/2/decision", data={"csrf": t, "decision": "rejected"})
        self.assertEqual(self.q("SELECT COUNT(*) FROM trainer_profiles")[0][0], 1)
        self.assertEqual(self.q("SELECT COUNT(*) FROM verification_records")[0][0], 2)
    def test_enquiry_status_update_and_history(self):
        self.c.post("/api/enquiries", json=ENQ); self.login(); t = self.tok()
        self.c.post("/admin/enquiries/1/status", data={"csrf": t, "status": "contacted"})
        self.assertEqual(self.q("SELECT status FROM enquiries")[0][0], "contacted")
        self.assertEqual(self.q("SELECT COUNT(*) FROM enquiry_status_history")[0][0], 2)
        self.assertEqual(self.c.post("/admin/enquiries/1/status", data={"csrf": t, "status": "bogus"}).status_code, 400)
    def test_admin_adds_skill_and_it_appears(self):
        self.login(); t = self.tok()
        self.c.post("/admin/skills", data={"csrf": t, "title": "Basic Excel", "category_id": "1", "level": "Beginner", "formats": "Online", "outcomes": "Use formulas"})
        self.assertEqual(self.c.get("/api/skills/basic-excel").json["format"], ["Online"])
        self.c.post("/admin/skills/15/toggle", data={"csrf": t}); self.assertEqual(self.c.get("/api/skills/basic-excel").status_code, 404)
    def test_private_files_not_served(self):
        for u in ("/.env", "/app/schema.sql", "/instance/t.db", "/scripts/catalog_seed.json", "/assets/../app/__init__.py"): self.assertEqual(self.c.get(u).status_code, 404, u)
        for u in ("/", "/explore.html", "/become-a-trainer.html", "/assets/app.js"): self.assertEqual(self.c.get(u).status_code, 200, u)
    def test_enquiry_status_lookup_is_post_and_rate_limited(self):
        ref=self.c.post('/api/enquiries',json=ENQ).json['reference']
        self.assertEqual(self.c.get(f'/api/enquiries/{ref}/status').status_code,405)
        self.app.config['RATE_PER_MIN']=2
        codes=[self.c.post(f'/api/enquiries/{ref}/status',json={'contact':'asha@example.com'}).status_code for _ in range(3)]
        self.assertEqual(codes,[200,200,429])
    def test_phone_normalisation_duplicate_enquiry(self):
        self.assertEqual(self.c.post("/api/enquiries", json={**ENQ, "contact":"9876543210"}).status_code, 201)
        self.assertEqual(self.c.post("/api/enquiries", json={**ENQ, "contact":"+91 98765 43210"}).status_code, 409)
        self.assertEqual(self.c.post("/api/enquiries", json={**ENQ, "contact":"09876543210"}).status_code, 409)
    def test_duration_constraints_and_unspecified(self):
        sid=self.q("SELECT id FROM skills WHERE slug='intro-python'")[0][0]
        with self.app.app_context():
            db=get_db()
            with self.assertRaises(Exception): db.execute("UPDATE skills SET duration_hours_min=0 WHERE id=?",(sid,))
            with self.assertRaises(Exception): db.execute("UPDATE skills SET duration_hours_min=10,duration_hours_max=5 WHERE id=?",(sid,))
        self.assertIsNone(self.q("SELECT duration_hours_min FROM skills WHERE id=?",(sid,))[0][0])
    def test_public_trainer_requires_consent_and_active_status(self):
        self.c.post("/api/trainer-applications",json=APP);self.login();t=self.tok()
        self.c.post("/admin/applications/1/decision",data={"csrf":t,"decision":"approved","notes":"identity checked"})
        profile=self.q("SELECT id FROM trainer_profiles WHERE application_id=1")[0][0]
        skill_id=self.q("SELECT id FROM skills WHERE slug='intro-python'")[0][0]
        with self.app.app_context():
            db=get_db();db.execute("INSERT INTO trainer_skills(trainer_id,skill_id,format) VALUES(?,?,?)",(profile,skill_id,"online"));db.commit()
        self.assertEqual(self.c.get('/api/trainers').json,[])
        self.c.post(f"/admin/trainers/{profile}/profile",data={"csrf":t,"display_name":"Ravi Teaches","bio":"Programming educator","status":"active","city":"Indore","public_consent":"on"})
        result=self.c.get('/api/trainers').json
        self.assertEqual(len(result),1);self.assertEqual(result[0]['display_name'],'Ravi Teaches');self.assertEqual(result[0]['skills'][0]['formats'],['online'])
        serial=json.dumps(result);self.assertNotIn('phone',serial);self.assertNotIn('email',serial);self.assertNotIn('review_notes',serial)
        self.c.post(f"/admin/trainers/{profile}/profile",data={"csrf":t,"display_name":"Ravi Teaches","bio":"Programming educator","status":"suspended","city":"Indore","public_consent":"on"})
        self.assertEqual(self.c.get('/api/trainers').json,[])
    def test_review_notes_can_be_saved_while_under_review(self):
        self.c.post('/api/trainer-applications',json=APP);self.login();t=self.tok()
        r=self.c.post('/admin/applications/1/review',data={"csrf":t,"notes":"Checking references"})
        self.assertEqual(r.status_code,302)
        row=self.q("SELECT status,review_notes,reviewed_by,reviewed_at FROM trainer_applications WHERE id=1")[0]
        self.assertEqual(row['status'],'under_review');self.assertEqual(row['review_notes'],'Checking references');self.assertIsNotNone(row['reviewed_at'])
    def test_html_rejected_ampersand_allowed(self):
        self.login();t=self.tok()
        self.assertEqual(self.c.post('/admin/categories',data={"csrf":t,"name":"Science <script>","blurb":"x"}).status_code,302)
        self.assertEqual(self.q("SELECT COUNT(*) FROM categories WHERE name LIKE '%script%'")[0][0],0)
        self.c.post('/admin/categories',data={"csrf":t,"name":"Arts & Crafts","blurb":"Creative & practical"})
        self.assertEqual(self.q("SELECT COUNT(*) FROM categories WHERE name='Arts & Crafts'")[0][0],1)
    def test_login_rotates_session_and_sets_bounded_permanent_session(self):
        self.c.get('/admin/login');before=self.c.get_cookie('session').value
        with self.c.session_transaction() as sess:csrf=sess['csrf']
        self.c.post('/admin/login',data={'csrf':csrf,'email':'admin@example.com','password':PW})
        after=self.c.get_cookie('session').value
        self.assertNotEqual(before,after)
        with self.c.session_transaction() as sess:self.assertTrue(sess.permanent);self.assertIn('auth_at',sess)
        self.assertEqual(self.app.permanent_session_lifetime.total_seconds(),8*60*60)
    def test_admin_session_has_absolute_expiry(self):
        self.login()
        with self.c.session_transaction() as sess:sess['auth_at']=0
        self.assertEqual(self.c.get('/admin/').status_code,302)
    def test_logout_revokes_previously_issued_session(self):
        self.login();old=self.c.get_cookie('session').value;t=self.tok()
        self.assertEqual(self.c.post('/admin/logout',data={"csrf":t}).status_code,302)
        self.c.set_cookie('session',old)
        self.assertEqual(self.c.get('/admin/').status_code,302)
    def test_forwarded_ip_is_ignored_without_trusted_proxy(self):
        auth._hits.clear()
        self.c.post('/api/contact',json={},environ_overrides={'REMOTE_ADDR':'127.0.0.1','HTTP_X_FORWARDED_FOR':'198.51.100.10'})
        self.assertIn(('contact','127.0.0.1'),auth._hits)
        proxy=create_app({'TESTING':True,'SECRET_KEY':'p','DATABASE':os.path.join(self.d.name,'proxy.db'),'TRUSTED_PROXY_COUNT':1,'RATE_PER_MIN':1000})
        init_db(proxy.config['DATABASE']);auth._hits.clear()
        proxy.test_client().post('/api/contact',json={},environ_overrides={'REMOTE_ADDR':'127.0.0.1','HTTP_X_FORWARDED_FOR':'198.51.100.10'})
        self.assertIn(('contact','198.51.100.10'),auth._hits)
    def test_security_headers_and_cookie_flags(self):
        r=self.c.get('/')
        self.assertIn("default-src 'self'",r.headers['Content-Security-Policy'])
        self.assertEqual(self.c.get('/missing-page.html').status_code,404)
        self.assertEqual(self.c.get('/api/no-such-route').json['error'],'Not found.')
        prod=create_app({"TESTING":True,"SECRET_KEY":"x"*48,"DATABASE":os.path.join(self.d.name,'prod.db'),"SESSION_COOKIE_SECURE":True})
        init_db(prod.config['DATABASE'])
        with prod.app_context():create_admin(get_db(),'prod@example.com',PW)
        pc=prod.test_client();login_page=pc.get('/admin/login',base_url='https://localhost')
        csrf=re.search(rb'name="csrf" value="([^"]+)"',login_page.data).group(1).decode()
        resp=pc.post('/admin/login',data={"csrf":csrf,"email":"prod@example.com","password":PW},base_url='https://localhost')
        cookie=resp.headers.get('Set-Cookie','')
        self.assertIn('HttpOnly',cookie);self.assertIn('SameSite=Lax',cookie);self.assertIn('Secure',cookie)

if __name__ == "__main__": unittest.main()
