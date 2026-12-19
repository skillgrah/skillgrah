import json,secrets,sqlite3
from flask import Blueprint,jsonify,request
from ..auth import rate_limit
from ..db import get_db
from ..services import field,contact_key,EMAIL
bp=Blueprint('public',__name__)
def body():
 d=request.get_json(silent=True); return d if isinstance(d,dict) else None
def bad(errs): return jsonify(error='Please correct the details and try again.',fields=errs),400
def catalog():
 db=get_db(); cats=[dict(r) for r in db.execute('SELECT slug,name,blurb FROM categories WHERE is_active=1 ORDER BY sort_order,id')]
 rows=db.execute("SELECT s.*,c.slug AS cat FROM skills s JOIN categories c ON c.id=s.category_id WHERE s.status='published' AND c.is_active=1 ORDER BY s.id")
 skills=[]
 for r in rows:
  skills.append({'id':r['slug'],'cat':r['cat'],'title':r['title'],'level':r['level'],'format':json.loads(r['formats']),'summary':r['summary'],'outcomes':json.loads(r['outcomes']),'prereq':r['prerequisites'],'duration_hours_min':r['duration_hours_min'],'duration_hours_max':r['duration_hours_max']})
 return cats,skills
@bp.get('/api/categories')
def categories(): return jsonify(catalog()[0])
@bp.get('/api/skills')
def skills():
 cat=request.args.get('category'); q=(request.args.get('q') or '').lower()
 return jsonify([s for s in catalog()[1] if (not cat or s['cat']==cat) and (not q or q in (s['title']+' '+s['summary']).lower())])
@bp.get('/api/skills/<slug>')
def skill(slug):
 s=next((x for x in catalog()[1] if x['id']==slug),None)
 return (jsonify(s),200) if s else (jsonify(error='Skill not found.'),404)
@bp.post('/api/enquiries')
@rate_limit('enquiry')
def enquiry():
 d=body()
 if d is None:return jsonify(error='Send JSON.'),400
 errs={}; name=field(d,'name','Name',errs,2,100); contact=field(d,'contact','Phone or email',errs,5,120); ck=contact_key(contact) if contact else None
 if contact and not ck:errs['contact']='Enter a valid email or Indian mobile number.'
 fmt=str(d.get('format') or 'either').lower()
 if fmt not in ('home','online','either'):errs['format']='Choose home, online or either.'
 loc=field(d,'location','Location',errs,1,120,False); msg=field(d,'message','Message',errs,1,1000,False)
 db=get_db(); sk=db.execute("SELECT id FROM skills WHERE slug=? AND status='published'",(str(d.get('skill_id','')),)).fetchone()
 if not sk:errs['skill_id']='Choose a valid skill.'
 if errs:return bad(errs)
 ref=secrets.token_hex(5).upper()
 try:
  cur=db.execute('INSERT INTO enquiries(ref,skill_id,learner_name,contact,contact_key,preferred_format,location,message) VALUES(?,?,?,?,?,?,?,?)',(ref,sk['id'],name,contact,ck,fmt,loc,msg))
  db.execute("INSERT INTO enquiry_status_history(enquiry_id,old_status,new_status,note) VALUES(?,?,?,?)",(cur.lastrowid,None,'new','Submitted by learner'));db.commit()
 except sqlite3.IntegrityError:
  db.rollback();return jsonify(error='You already have an open enquiry for this skill and contact.'),409
 return jsonify(reference=ref,status='new',message=f'Enquiry received. Your reference is {ref}. This is not a booking: we will contact you about next steps.'),201
@bp.post('/api/enquiries/<ref>/status')
@rate_limit('enquiry-status')
def enquiry_status(ref):
 d=body()
 if d is None:return jsonify(error='Send JSON.'),400
 ck=contact_key(str(d.get('contact') or '').strip())
 r=get_db().execute('SELECT status,updated_at FROM enquiries WHERE ref=? AND contact_key=?',(ref.upper(),ck or '')).fetchone() if ck else None
 return (jsonify(status=r['status'],updated_at=r['updated_at']),200) if r else (jsonify(error='No enquiry found for that reference and contact.'),404)
@bp.post('/api/trainer-applications')
@rate_limit('trainer')
def trainer_application():
 d=body()
 if d is None:return jsonify(error='Send JSON.'),400
 errs={}; name=field(d,'name','Full name',errs,2,100); email=field(d,'email','Email',errs,5,120)
 if email and not EMAIL.match(email):errs['email']='Enter a valid email address.'
 phone=field(d,'phone','Phone',errs,10,20); skill=field(d,'skill','Skill',errs,2,120,True,True); exp=field(d,'experience','Experience',errs,10,2000)
 if d.get('consent') not in (True,'on','true'):errs['consent']='Please confirm the declaration.'
 db=get_db(); c=str(d.get('category','')).strip(); cat=db.execute('SELECT id FROM categories WHERE name=? OR slug=?',(c,c)).fetchone()
 if not cat:errs['category']='Choose a category.'
 if errs:return bad(errs)
 if db.execute("SELECT 1 FROM trainer_applications WHERE email=? AND lower(skill_text)=lower(?) AND status IN('pending','under_review')",(email,skill)).fetchone():return jsonify(error='An application for this skill from this email is already being reviewed.'),409
 db.execute('INSERT INTO trainer_applications(full_name,email,phone,category_id,skill_text,experience) VALUES(?,?,?,?,?,?)',(name,email,phone,cat['id'],skill,exp));db.commit()
 return jsonify(status='pending',message='Application received. Our team will review it. Approval is never automatic.'),201
@bp.post('/api/contact')
@rate_limit('contact')
def contact():
 d=body()
 if d is None:return jsonify(error='Send JSON.'),400
 errs={}; name=field(d,'name','Name',errs,2,100); email=field(d,'email','Email',errs,5,120); msg=field(d,'message','Message',errs,5,2000)
 if email and not EMAIL.match(email):errs['email']='Enter a valid email address.'
 if errs:return bad(errs)
 get_db().execute('INSERT INTO contact_messages(name,email,message) VALUES(?,?,?)',(name,email,msg));get_db().commit()
 return jsonify(message='Message received. It is stored for our team; no email notification is sent automatically.'),201
@bp.get('/api/trainers')
def trainers():
 rows=get_db().execute("""SELECT DISTINCT p.id,COALESCE(NULLIF(p.display_name,''),p.full_name) AS display_name,p.bio,p.city
 FROM trainer_profiles p JOIN trainer_applications a ON a.id=p.application_id JOIN trainer_skills ts ON ts.trainer_id=p.id JOIN skills s ON s.id=ts.skill_id
 WHERE a.status='approved' AND p.status='active' AND p.public_consent=1 AND p.city<>'' AND s.status='published' ORDER BY p.id""").fetchall()
 result=[]
 for p in rows:
  ss=get_db().execute("SELECT s.slug,s.title,GROUP_CONCAT(ts.format) AS formats FROM trainer_skills ts JOIN skills s ON s.id=ts.skill_id WHERE ts.trainer_id=? AND s.status='published' GROUP BY s.id,s.slug,s.title ORDER BY s.title",(p['id'],)).fetchall()
  result.append({'id':p['id'],'display_name':p['display_name'],'bio':p['bio'],'city':p['city'],'skills':[{'id':x['slug'],'title':x['title'],'formats':x['formats'].split(',')} for x in ss]})
 return jsonify(result)
