import re, sqlite3
from werkzeug.security import generate_password_hash
EMAIL = re.compile(r"^[^@\s]{1,64}@[^@\s]+\.[^@\s]+$")
FORMATS = {"at_home", "trainer_location", "online"}
def field(d, key, label, errs, lo=1, hi=200, required=True, reject_markup=False):
    v=d.get(key); v=v.strip() if isinstance(v,str) else ""
    if not v:
        if required: errs[key]=f"{label} is required."
        return ""
    if not lo <= len(v) <= hi: errs[key]=f"{label} must be {lo} to {hi} characters."
    if reject_markup and ("<" in v or ">" in v or re.search(r"(?i)(?:javascript|data|vbscript):\S+",v)): errs[key]=f"{label} contains invalid markup."
    return v
def contact_key(v):
    if EMAIL.match(v): return v.strip().lower()
    if not re.fullmatch(r"\+?[\d\-\s()]+",v): return None
    d=re.sub(r"\D","",v)
    if len(d)==11 and d.startswith("0"): d=d[1:]
    if len(d)==12 and d.startswith("91"): d=d[2:]
    if len(d)==10 and d[0] in "6789": return "+91"+d
    return None
def slugify(t): return re.sub(r"[^a-z0-9]+","-",t.lower()).strip("-")
def create_admin(db,email,password):
    if not EMAIL.match(email): raise ValueError("Invalid email address.")
    if len(password)<12: raise ValueError("Password must be at least 12 characters.")
    try: db.execute("INSERT INTO users(email,password_hash,role) VALUES(?,?,'admin')",(email,generate_password_hash(password))); db.commit()
    except sqlite3.IntegrityError: raise ValueError("A user with this email already exists.")
