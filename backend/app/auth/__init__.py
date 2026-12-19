import functools, hmac, secrets, time
from collections import defaultdict, deque
from flask import abort, current_app, g, jsonify, redirect, request, session, url_for
from ..db import get_db
_hits=defaultdict(deque); _last_prune=0; _redis=None
def client_key(): return request.remote_addr or "unknown"
def rate_limit(name,per_min=None):
 def deco(f):
  @functools.wraps(f)
  def w(*a,**k):
   global _last_prune,_redis
   limit=per_min or current_app.config["RATE_PER_MIN"]; redis_url=current_app.config.get("REDIS_URL")
   if redis_url:
    try:
     if _redis is None:
      import redis; _redis=redis.Redis.from_url(redis_url, socket_connect_timeout=1, socket_timeout=1)
     key=f"skillgrah:rate:{name}:{client_key()}"; now=time.time(); member=str(secrets.token_hex(8))
     script="local k=KEYS[1]; local now=tonumber(ARGV[1]); local lim=tonumber(ARGV[2]); redis.call('ZREMRANGEBYSCORE',k,0,now-60); local n=redis.call('ZCARD',k); if n>=lim then redis.call('EXPIRE',k,120); return 0 end; redis.call('ZADD',k,now,ARGV[3]); redis.call('EXPIRE',k,120); return 1"
     if not _redis.eval(script,1,key,now,limit,member): return jsonify(error="Too many requests. Please wait a minute and try again."),429
    except Exception:
     current_app.logger.warning("Redis rate limiter unavailable; using bounded in-memory fallback")
     redis_url=None
   if not redis_url:
    now=time.monotonic(); key=(name,client_key()); q=_hits[key]
    while q and now-q[0]>=60:q.popleft()
    if now-_last_prune>300 or len(_hits)>50000:
     for old in list(_hits):
      while _hits[old] and now-_hits[old][0]>=60:_hits[old].popleft()
      if not _hits[old]:_hits.pop(old,None)
     if len(_hits)>50000:
      oldest=sorted(_hits,key=lambda k:_hits[k][0] if _hits[k] else now)
      for old in oldest[:len(_hits)-50000]:_hits.pop(old,None)
     _last_prune=now
    if len(q)>=limit:return jsonify(error="Too many requests. Please wait a minute and try again."),429
    q.append(now)
   return f(*a,**k)
  return w
 return deco
def csrf_token():
 if "csrf" not in session: session["csrf"]=secrets.token_hex(32)
 return session["csrf"]
def check_csrf():
 supplied=request.form.get("csrf","") or (request.get_json(silent=True) or {}).get("csrf","")
 if not hmac.compare_digest(str(supplied),str(session.get("csrf","-"))): abort(400)
def admin_required(f):
 @functools.wraps(f)
 def w(*a,**k):
  uid=session.get("uid")
  u=get_db().execute("SELECT id,email,session_version FROM users WHERE id=? AND role='admin' AND is_active=1",(uid,)).fetchone() if uid else None
  issued=session.get('auth_at')
  expired=not isinstance(issued,(int,float)) or time.time()-issued>current_app.permanent_session_lifetime.total_seconds()
  if not u or session.get('sv') != u['session_version'] or expired: session.clear(); return (jsonify(error="Authentication required."),401) if request.path.startswith("/api/") else redirect(url_for("admin.login"))
  g.admin=u
  if request.method in ("POST","PUT","PATCH","DELETE"): check_csrf()
  return f(*a,**k)
 return w
