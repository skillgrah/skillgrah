import os, json, logging, sqlite3
from urllib.parse import quote
from xml.sax.saxutils import escape
from datetime import timedelta
from flask import Flask, abort, jsonify, request, send_from_directory, Response, render_template
from werkzeug.middleware.proxy_fix import ProxyFix
from .db import close_db
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGES={"index","explore","category","skill","become-a-trainer","about","contact","privacy","terms","learner-experience"}
def create_app(test_config=None):
 try:
  from dotenv import load_dotenv; load_dotenv(os.path.join(ROOT,".env"))
 except ImportError: pass
 app=Flask(__name__,static_folder=None)
 session_hours=int(os.environ.get("SESSION_LIFETIME_HOURS","8"))
 proxy_count=int(os.environ.get("TRUSTED_PROXY_COUNT","0"))
 if not 1 <= session_hours <= 24: raise RuntimeError("SESSION_LIFETIME_HOURS must be between 1 and 24.")
 if proxy_count < 0: raise RuntimeError("TRUSTED_PROXY_COUNT cannot be negative.")
 class JsonLogFormatter(logging.Formatter):
  def format(self,record):
   return json.dumps({"timestamp":self.formatTime(record),"level":record.levelname,"logger":record.name,"message":record.getMessage()},ensure_ascii=False)
 for handler in app.logger.handlers: handler.setFormatter(JsonLogFormatter())
 app.config.from_mapping(SECRET_KEY=os.environ.get("SECRET_KEY"),DATABASE=os.environ.get("DATABASE",os.path.join(ROOT,"instance","skillgrah.db")),SESSION_COOKIE_HTTPONLY=True,SESSION_COOKIE_SAMESITE="Lax",SESSION_REFRESH_EACH_REQUEST=False,SESSION_COOKIE_SECURE=os.environ.get("SESSION_COOKIE_SECURE","true").lower() not in ("0","false","no"),PERMANENT_SESSION_LIFETIME=timedelta(hours=session_hours),RATE_PER_MIN=int(os.environ.get("RATE_PER_MIN","10")),REDIS_URL=os.environ.get("REDIS_URL"),TRUSTED_PROXY_COUNT=proxy_count,SITE_URL=os.environ.get("SITE_URL","http://localhost:5000").rstrip("/"),MAX_CONTENT_LENGTH=64*1024)
 if test_config: app.config.update(test_config)
 secret=app.config["SECRET_KEY"]
 if not secret or (not app.testing and (len(secret)<32 or secret.lower().startswith(("change-me","replace-with","your-secret")))): raise RuntimeError("Set SECRET_KEY to a non-placeholder random value of at least 32 characters.")
 count=int(app.config.get("TRUSTED_PROXY_COUNT",0))
 if count>0: app.wsgi_app=ProxyFix(app.wsgi_app,x_for=count,x_proto=count,x_host=count)
 from .routes import public,admin
 from . import cli
 app.register_blueprint(public.bp); app.register_blueprint(admin.bp); cli.register(app); app.teardown_appcontext(close_db)
 @app.get("/")
 def home(): return send_from_directory(ROOT,"index.html")
 @app.get("/<page>.html")
 def page(page):
  if page not in PAGES: abort(404)
  if page == "category":
   from .db import get_db
   slug=(request.args.get("c") or "").strip()[:120]
   row=get_db().execute("SELECT slug,name,blurb FROM categories WHERE slug=? AND is_active=1",(slug,)).fetchone() if slug else None
   title=(row["name"]+" skills | Skillgrah") if row else "Category not found | Skillgrah"
   description=(row["blurb"] or ("Explore skills in "+row["name"]+" on Skillgrah.")) if row else "This category is unavailable. Browse the Skillgrah skills catalogue."
   canonical=app.config["SITE_URL"]+"/category.html?c="+quote(row["slug"]) if row else app.config["SITE_URL"]+"/explore.html"
   return render_template("category_public.html",seo_title=title,seo_heading=row["name"] if row else "Category not found",seo_description=description,canonical=canonical,noindex=not bool(row),category_slug=row["slug"] if row else "")
  if page == "skill":
   from .db import get_db
   slug=(request.args.get("id") or "").strip()[:120]
   row=get_db().execute("SELECT s.slug,s.title,s.summary FROM skills s JOIN categories c ON c.id=s.category_id WHERE s.slug=? AND s.status='published' AND c.is_active=1",(slug,)).fetchone() if slug else None
   title=(row["title"]+" | Skillgrah") if row else "Skill not found | Skillgrah"
   description=(row["summary"] or ("Explore "+row["title"]+" on Skillgrah.")) if row else "This skill is unavailable. Browse the Skillgrah skills catalogue."
   canonical=app.config["SITE_URL"]+"/skill.html?id="+quote(row["slug"]) if row else app.config["SITE_URL"]+"/explore.html"
   return render_template("skill_public.html",seo_title=title,seo_heading=row["title"] if row else "Skill not found",seo_description=description,canonical=canonical,noindex=not bool(row),skill_slug=row["slug"] if row else "")
  return send_from_directory(ROOT,page+".html")
 @app.get("/assets/<path:f>")
 def assets(f): return send_from_directory(os.path.join(ROOT,"assets"),f)
 @app.get("/favicon.svg")
 def favicon(): return send_from_directory(os.path.join(ROOT,"assets"),"favicon.svg")
 @app.get("/healthz")
 def healthz():
  try:
   from .db import get_db
   get_db().execute("SELECT 1").fetchone()
   return jsonify(status="ok",database="ok"),200
  except sqlite3.Error:
   return jsonify(status="unhealthy",database="unavailable"),503
 @app.get("/sitemap.xml")
 def sitemap():
  base=app.config["SITE_URL"]
  pages=["","explore.html","learner-experience.html","about.html","become-a-trainer.html","contact.html","privacy.html","terms.html"]
  try:
   from .db import get_db
   db=get_db()
   pages.extend('category.html?c='+quote(r['slug']) for r in db.execute('SELECT slug FROM categories WHERE is_active=1'))
   pages.extend('skill.html?id='+quote(r['slug']) for r in db.execute("SELECT s.slug FROM skills s JOIN categories c ON c.id=s.category_id WHERE s.status='published' AND c.is_active=1"))
  except sqlite3.OperationalError:
   pass
  urls="".join(f"<url><loc>{escape(base+'/'+p)}</loc></url>" for p in pages)
  return Response('<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'+urls+'</urlset>',mimetype="application/xml")
 @app.get("/robots.txt")
 def robots():
  base=app.config["SITE_URL"]
  return Response("User-agent: *\nAllow: /\nDisallow: /admin\nDisallow: /admin/\nDisallow: /api/admin\nSitemap: "+base+"/sitemap.xml\n",mimetype="text/plain")
 @app.after_request
 def headers(r):
  r.headers.update({"X-Content-Type-Options":"nosniff","X-Frame-Options":"DENY","Referrer-Policy":"strict-origin-when-cross-origin","Permissions-Policy":"camera=(), microphone=(), geolocation=()","Content-Security-Policy":"default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; font-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'; form-action 'self'"})
  if request.path.startswith("/admin"): r.headers["Cache-Control"]="no-store"
  if request.is_secure: r.headers["Strict-Transport-Security"]="max-age=31536000; includeSubDomains"
  return r
 def err_response(msg,code):
  if request.path.startswith("/api/"): return jsonify(error=msg),code
  if code==404: return send_from_directory(ROOT,"404.html"),404
  return ("Request could not be completed.",code)
 for code,msg in ((404,"Not found."),(405,"Method not allowed."),(413,"Request too large."),(400,"Bad request.")):
  app.register_error_handler(code,lambda e,m=msg,c=code:err_response(m,c))
 @app.errorhandler(500)
 def err(e): return err_response("Something went wrong. Please try again.",500)
 return app
