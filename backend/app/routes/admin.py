import json,sqlite3,time,math
from flask import Blueprint,abort,g,redirect,render_template,request,session,url_for,flash
from werkzeug.security import check_password_hash
from ..auth import admin_required,check_csrf,csrf_token,rate_limit
from ..db import get_db
from ..services import field,slugify,FORMATS
bp=Blueprint('admin',__name__,url_prefix='/admin',template_folder='../templates')
DUMMY='scrypt:32768:8:1$x$'+'0'*128
ENQ=('new','contacted','matched','closed')
def show(view,**k):return render_template('admin.html',view=view,csrf=csrf_token(),admin=getattr(g,'admin',None),**k)
@bp.route('/login',methods=['GET','POST'])
@rate_limit('login',10)
def login():
 if request.method=='POST':
  check_csrf();db=get_db();u=db.execute("SELECT * FROM users WHERE email=? AND role='admin' AND is_active=1",(request.form.get('email','').strip(),)).fetchone()
  ok=check_password_hash(u['password_hash'] if u else DUMMY,request.form.get('password',''))
  if u and ok:
   session.clear();session.permanent=True;session['uid']=u['id'];session['sv']=u['session_version'];session['auth_at']=int(time.time());csrf_token();return redirect(url_for('admin.dashboard'))
  flash('Email or password is incorrect.')
 return show('login')
@bp.post('/logout')
@admin_required
def logout():
 db=get_db();db.execute('UPDATE users SET session_version=session_version+1 WHERE id=?',(g.admin['id'],));db.commit();session.clear();return redirect(url_for('admin.login'))
@bp.get('/')
@admin_required
def dashboard():
 db=get_db();n=lambda q:db.execute(q).fetchone()[0]
 stats={'New enquiries':n("SELECT COUNT(*) FROM enquiries WHERE status='new'"),'Pending applications':n("SELECT COUNT(*) FROM trainer_applications WHERE status IN('pending','under_review')"),'Published skills':n("SELECT COUNT(*) FROM skills WHERE status='published'"),'Active trainers':n("SELECT COUNT(*) FROM trainer_profiles WHERE status='active'"),'Contact messages':n('SELECT COUNT(*) FROM contact_messages')}
 recent=db.execute('SELECT h.*,e.ref FROM enquiry_status_history h JOIN enquiries e ON e.id=h.enquiry_id ORDER BY h.id DESC LIMIT 10').fetchall();return show('dashboard',stats=stats,recent=recent)
@bp.get('/enquiries')
@admin_required
def enquiries():
 st=request.args.get('status');selected=st if st in ENQ else None;rows=get_db().execute('SELECT e.*,s.title FROM enquiries e JOIN skills s ON s.id=e.skill_id WHERE (? IS NULL OR e.status=?) ORDER BY e.id DESC LIMIT 200',(selected,selected)).fetchall();return show('enquiries',rows=rows,ENQ=ENQ)
@bp.post('/enquiries/<int:i>/status')
@admin_required
def enquiry_status(i):
 new=request.form.get('status');db=get_db();e=db.execute('SELECT status FROM enquiries WHERE id=?',(i,)).fetchone()
 if not e:abort(404)
 if new not in ENQ:abort(400)
 if new!=e['status']:
  try:
   db.execute('UPDATE enquiries SET status=?,updated_at=CURRENT_TIMESTAMP WHERE id=?',(new,i));db.execute('INSERT INTO enquiry_status_history(enquiry_id,old_status,new_status,changed_by,note) VALUES(?,?,?,?,?)',(i,e['status'],new,g.admin['id'],request.form.get('note','')[:300]));db.commit()
  except sqlite3.IntegrityError:db.rollback();flash('Cannot reopen: another open enquiry exists for this learner and skill.')
 return redirect(url_for('admin.enquiries'))
@bp.get('/applications')
@admin_required
def applications():
 rows=get_db().execute('SELECT a.*,c.name AS category FROM trainer_applications a LEFT JOIN categories c ON c.id=a.category_id ORDER BY a.id DESC LIMIT 200').fetchall();return show('applications',rows=rows)
@bp.get('/applications/<int:i>')
@admin_required
def application(i):
 db=get_db();a=db.execute('SELECT a.*,c.name AS category FROM trainer_applications a LEFT JOIN categories c ON c.id=a.category_id WHERE a.id=?',(i,)).fetchone()
 if not a:abort(404)
 profile=db.execute('SELECT * FROM trainer_profiles WHERE application_id=?',(i,)).fetchone()
 cats=db.execute('SELECT id,name FROM categories WHERE is_active=1 ORDER BY sort_order').fetchall();skills=db.execute('SELECT id,title FROM skills WHERE status=\'published\' ORDER BY title').fetchall()
 return show('application',a=a,profile=profile,cats=cats,skills=skills,checks=db.execute('SELECT * FROM verification_records WHERE application_id=? ORDER BY id DESC',(i,)).fetchall(),assignments=db.execute('SELECT ts.*,s.title FROM trainer_skills ts JOIN skills s ON s.id=ts.skill_id WHERE ts.trainer_id=?',(profile['id'],)).fetchall() if profile else [],formats=('at_home','trainer_location','online'))
@bp.post('/applications/<int:i>/review')
@admin_required
def save_review(i):
 db=get_db();a=db.execute('SELECT status FROM trainer_applications WHERE id=?',(i,)).fetchone()
 if not a:abort(404)
 if a['status'] in ('approved','rejected'):flash('A decided application cannot be edited.');return redirect(url_for('admin.application',i=i))
 db.execute("UPDATE trainer_applications SET status='under_review',reviewed_by=?,reviewed_at=CURRENT_TIMESTAMP,review_notes=?,updated_at=CURRENT_TIMESTAMP WHERE id=?",(g.admin['id'],request.form.get('notes','').strip()[:1000],i));db.commit();flash('Review notes saved.');return redirect(url_for('admin.application',i=i))
@bp.post('/applications/<int:i>/decision')
@admin_required
def decision(i):
 d=request.form.get('decision');notes=request.form.get('notes','').strip()[:1000];db=get_db();a=db.execute('SELECT * FROM trainer_applications WHERE id=?',(i,)).fetchone()
 if not a:abort(404)
 if d not in ('approved','rejected'):abort(400)
 if a['status'] in ('approved','rejected'):flash('This application is already decided.');return redirect(url_for('admin.application',i=i))
 db.execute('UPDATE trainer_applications SET status=?,reviewed_by=?,reviewed_at=CURRENT_TIMESTAMP,review_notes=?,updated_at=CURRENT_TIMESTAMP WHERE id=?',(d,g.admin['id'],notes,i))
 db.execute('INSERT INTO verification_records(application_id,check_type,result,notes,verified_by) VALUES(?,?,?,?,?)',(i,'admin_review','passed' if d=='approved' else 'failed',notes,g.admin['id']))
 if d=='approved':db.execute("INSERT INTO trainer_profiles(application_id,full_name,display_name,email,phone,bio,public_consent,status) VALUES(?,?,?,?,?,?,0,'active')",(i,a['full_name'],a['full_name'],a['email'],a['phone'],''))
 db.commit();flash(f'Application marked {d}. Profile remains unpublished until consent and publication are enabled.');return redirect(url_for('admin.application',i=i))
@bp.post('/trainers/<int:i>/profile')
@admin_required
def update_trainer(i):
 db=get_db();p=db.execute('SELECT id FROM trainer_profiles WHERE id=?',(i,)).fetchone()
 if not p:abort(404)
 name=request.form.get('display_name','').strip()[:100];bio=request.form.get('bio','').strip()[:1000];city=request.form.get('city','').strip()[:100];consent=1 if request.form.get('public_consent')=='on' else 0;status=request.form.get('status')
 if not name or not city or status not in ('active','suspended'):abort(400)
 db.execute('UPDATE trainer_profiles SET display_name=?,bio=?,city=?,public_consent=?,status=?,updated_at=CURRENT_TIMESTAMP WHERE id=?',(name,bio,city,consent,status,i));db.commit();flash('Trainer profile updated.');return redirect(url_for('admin.application',i=db.execute('SELECT application_id FROM trainer_profiles WHERE id=?',(i,)).fetchone()[0]))
@bp.post('/trainers/<int:i>/skills')
@admin_required
def assign_skill(i):
 db=get_db();skill_id=request.form.get('skill_id',type=int);fmt=request.form.get('format')
 if fmt not in FORMATS or not db.execute('SELECT 1 FROM trainer_profiles WHERE id=?',(i,)).fetchone() or not db.execute("SELECT 1 FROM skills WHERE id=? AND status='published'",(skill_id,)).fetchone():abort(400)
 try:db.execute('INSERT INTO trainer_skills(trainer_id,skill_id,format) VALUES(?,?,?)',(i,skill_id,fmt));db.commit()
 except sqlite3.IntegrityError:flash('This skill is already assigned to the trainer.')
 return redirect(url_for('admin.application',i=db.execute('SELECT application_id FROM trainer_profiles WHERE id=?',(i,)).fetchone()[0]))
@bp.post('/trainers/<int:i>/skills/<int:si>/remove')
@admin_required
def remove_skill(i,si):
 db=get_db();profile=db.execute('SELECT application_id FROM trainer_profiles WHERE id=?',(i,)).fetchone()
 if not profile:abort(404)
 db.execute('DELETE FROM trainer_skills WHERE trainer_id=? AND id=?',(i,si));db.commit();return redirect(url_for('admin.application',i=profile['application_id']))
@bp.get('/catalog')
@admin_required
def catalog():
 db=get_db();return show('catalog',cats=db.execute('SELECT * FROM categories ORDER BY sort_order,id').fetchall(),skills=db.execute('SELECT s.*,c.name AS cat FROM skills s JOIN categories c ON c.id=s.category_id ORDER BY s.id').fetchall())
@bp.post('/categories')
@admin_required
def add_category():
 e={};n=field(request.form,'name','Name',e,2,80,True,True);b=field(request.form,'blurb','Description',e,1,200,False,True)
 if e or not slugify(n):flash('Category name is invalid.');return redirect(url_for('admin.catalog'))
 try:get_db().execute('INSERT INTO categories(slug,name,blurb,sort_order) VALUES(?,?,?,(SELECT COALESCE(MAX(sort_order),0)+1 FROM categories))',(slugify(n),n,b));get_db().commit()
 except sqlite3.IntegrityError:flash('That category already exists.')
 return redirect(url_for('admin.catalog'))
@bp.post('/skills')
@admin_required
def add_skill():
 f=request.form;e={};t=field(f,'title','Title',e,2,120,True,True);s=field(f,'summary','Summary',e,1,300,False,True);raw_formats=f.getlist('formats');fm=[x for x in raw_formats if x in ('Home','Online')];out=[l.strip()[:150] for l in f.get('outcomes','').splitlines() if l.strip()][:8]
 db=get_db();cat=db.execute('SELECT id FROM categories WHERE id=?',(f.get('category_id',type=int),)).fetchone();level=f.get('level');lo_raw=f.get('duration_hours_min','').strip();hi_raw=f.get('duration_hours_max','').strip()
 try: lo=float(lo_raw) if lo_raw else None; hi=float(hi_raw) if hi_raw else None
 except ValueError: lo=hi=-1
 if e or any(x not in ('Home','Online') for x in raw_formats) or not cat or level not in ('Beginner','Intermediate','Advanced') or not slugify(t) or (lo is not None and (not math.isfinite(lo) or lo<=0)) or (hi is not None and (not math.isfinite(hi) or hi<=0 or (lo is not None and hi<lo))):flash('Check skill details and duration values.');return redirect(url_for('admin.catalog'))
 try:db.execute('INSERT INTO skills(slug,category_id,title,level,formats,summary,outcomes,prerequisites,duration_hours_min,duration_hours_max) VALUES(?,?,?,?,?,?,?,?,?,?)',(slugify(t),cat['id'],t,level,json.dumps(fm or ['Home']),s,json.dumps(out),f.get('prerequisites','None')[:150] or 'None',lo,hi));db.commit()
 except sqlite3.IntegrityError:flash('A skill with that title already exists.')
 return redirect(url_for('admin.catalog'))
@bp.post('/skills/<int:i>/toggle')
@admin_required
def toggle_skill(i):
 get_db().execute("UPDATE skills SET status=CASE status WHEN 'published' THEN 'archived' ELSE 'published' END,updated_at=CURRENT_TIMESTAMP WHERE id=?",(i,));get_db().commit();return redirect(url_for('admin.catalog'))
