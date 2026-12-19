# Skillgrah

**Skills at Your Home** — a skill-learning marketplace beginning in Indore, Madhya Pradesh.

Skillgrah connects learners, trainers and administrators. The current implementation supports a public skills catalogue, learner enquiries, trainer applications, human review, admin-managed trainer profiles and publication controls. It is not yet a booking or payments platform.


## Brand assets

The integrated logo variants, app icons, favicon and web palette are documented in [`BRAND_GUIDE.md`](BRAND_GUIDE.md).

## Current implementation

- Flask application with raw SQLite queries and a vanilla HTML/CSS/JavaScript frontend.
- SQLite catalogue for seven foundational categories and skill listings.
- Public category, skill, trainer, enquiry, trainer-application and contact APIs.
- Search and filters for keyword, category, level, format and explicitly supplied duration ranges.
- Duration fields are nullable. Existing skills are not assigned invented durations and display **Not specified**.
- Admin authentication, CSRF-protected admin mutations, session rotation and server-side logout revocation using a per-user session version.
- Trainer application review states: `pending`, `under_review`, `approved`, `rejected`.
- Trainer profile states: `active`, `suspended`. Public profiles require an approved application, active status, explicit publication consent, a city and at least one published skill assignment.
- Public trainer API responses contain only ID, display name, city, public biography and assigned public skill/format information. Contact details and internal review data are excluded.
- Security headers, a restrictive script CSP, safe DOM text rendering and custom browser/API 404 responses.
- Optional Redis-backed rate limiting; bounded in-memory fallback for local development.

## Planned, not currently implemented

- Booking, scheduling, payment collection, refunds and trainer payouts.
- Learner accounts, progress tracking and automated notifications.
- Ratings, reviews, learner reporting and dispute workflows.
- Trainer self-service dashboards and availability management.
- Automated identity or qualification verification. Approval is a human admin decision; the platform must not imply a check was completed unless it was recorded.

## Repository layout

```text
app/                  Flask app factory, raw SQL schema, DB helpers, routes, auth
assets/               Vanilla JS, CSS, public configuration and SVG favicon
migrations/            Alembic environment, baseline SQL and versioned migrations
scripts/               Catalogue seed data
 tests/                Python backend tests
 tests-js/             Optional Node/jsdom frontend contract tests
```

## Requirements

- Python 3.10+ (Python 3.12 recommended)
- Flask, python-dotenv, Alembic and redis Python packages (see `requirements.txt`)
- SQLite
- Optional: Redis for shared rate limits across multiple workers
- Optional frontend test tooling: Node.js 22+ and npm; Node is not required to serve the application

## Local setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Generate a secret instead of using the example placeholder:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Put the generated value in `.env` as `SECRET_KEY`. For local HTTP development set `SESSION_COOKIE_SECURE=false`; for HTTPS production keep it `true`.

Initialize a new database and load the catalogue:

```bash
flask --app app:create_app init-db
flask --app app:create_app seed-catalog
flask --app app:create_app create-admin
flask --app app:create_app run --debug
```

Open `http://127.0.0.1:5000`. The `init-db` command does not overwrite a database that already contains the `users` table. Back up the database before applying migrations.

## Existing database migration

The baseline migration (`0001_baseline`) represents the original schema in `migrations/legacy_schema.sql`. For an existing database created from that original schema, first back it up and point `DATABASE` to it. Then stamp the baseline (this records the existing schema version; it does not modify application tables) and apply the completion migration:

```bash
export DATABASE="$PWD/instance/skillgrah.db"
alembic -c alembic.ini stamp 0001_baseline
flask --app app:create_app db-migrate
flask --app app:create_app db-status
```

Do **not** stamp a database unless it actually matches the original baseline schema. If it was partially migrated or has a different schema, inspect and reconcile it before proceeding. Alembic uses SQLite batch/table-rebuild operations for the changed trainer relationship table and nullable duration/profile columns. Take a tested backup first. The migration maps the legacy `both` trainer format into two rows (`at_home` and `online`) so both capabilities are preserved. A downgrade is refused if a `trainer_location` assignment exists or if newly added trainer publication/city or duration data would be discarded. The contact-key migration is reversible from the original stored contact field.

For a fresh database, use `flask init-db`; it creates the current schema and marks the current Alembic revision. Do not run the baseline migration against that database.

## Environment configuration

| Variable | Purpose | Default |
|---|---|---|
| `SECRET_KEY` | Flask signing key; required, 32+ characters outside tests | none |
| `DATABASE` | SQLite file path | `instance/skillgrah.db` |
| `SESSION_COOKIE_SECURE` | Secure cookie flag; true in production | `true` |
| `SESSION_LIFETIME_HOURS` | Absolute admin session lifetime | `8` |
| `RATE_PER_MIN` | Requests per limiter key/minute | `10` |
| `REDIS_URL` | Optional shared rate-limit store | unset (memory fallback) |
| `TRUSTED_PROXY_COUNT` | Exact trusted proxy count for Werkzeug ProxyFix | `0` |
| `SITE_URL` | Canonical absolute base URL for sitemap | `http://localhost:5000` |

Do not trust forwarded headers unless the app is behind the configured number of controlled reverse proxies. Configure Nginx/Caddy to overwrite incoming forwarding headers and set `TRUSTED_PROXY_COUNT` to the exact number of proxies, not an estimate.

Example Nginx proxy headers:

```nginx
proxy_set_header Host $host;
proxy_set_header X-Real-IP $remote_addr;
proxy_set_header X-Forwarded-For $remote_addr;
proxy_set_header X-Forwarded-Proto $scheme;
```

With one trusted reverse proxy, set `TRUSTED_PROXY_COUNT=1`. Keep `0` when directly exposed or when the proxy chain is not controlled. Example Caddy configuration (Caddy manages the forwarding headers):

```caddyfile
example.com {
    reverse_proxy 127.0.0.1:5000
}
```

Redis is optional. Configure `REDIS_URL=redis://...` for a shared limiter in multi-worker deployments. If Redis is unavailable, the app falls back to in-memory limiting; that fallback is process-local and is not sufficient for coordinated multi-worker enforcement.

## API contract

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/categories` | Active categories |
| GET | `/api/skills` | Published skills; optional `category` and `q` |
| GET | `/api/skills/<slug>` | One published skill |
| GET | `/api/trainers` | Approved, active, consented, published trainer profiles |
| POST | `/api/enquiries` | Submit a learner enquiry; JSON body |
| POST | `/api/enquiries/<reference>/status` | Lookup status using `contact` in JSON body |
| POST | `/api/trainer-applications` | Submit a trainer application |
| POST | `/api/contact` | Store a contact message |

Public JSON POST endpoints are stateless and do not authenticate or mutate a browser session; they require `application/json`, which prevents ordinary cross-site HTML form submission. They are rate limited. Admin/session-backed POST endpoints require a synchronizer CSRF token. No CORS origins are enabled by default.

The public trainer API deliberately excludes phone, email, verification documents, reviewer identity, review notes, password and session data. It also excludes suspended, unapproved, unpublished or skill-less profiles.

## Database and migrations

The application continues to use raw SQL and `sqlite3`; Alembic is used only as the schema-versioning/migration runner. Fresh initialization uses `app/schema.sql`. Existing databases must follow the baseline-stamp procedure above. Migration downgrade operations are provided where SQLite can safely rebuild the affected tables; always test rollback against a copy before relying on it.

### PostgreSQL portability guide (not implemented support)

PostgreSQL is not currently supported or tested by the application runtime. A future port must:

1. Replace direct `sqlite3` connection handling with a DB-API adapter or a PostgreSQL driver while retaining the raw SQL service layer.
2. Review SQLite-specific partial indexes, `PRAGMA foreign_keys`, `CURRENT_TIMESTAMP`, conflict behaviour, integer primary keys and table-rebuild migration operations.
3. Translate SQLite partial unique indexes and check constraints into PostgreSQL equivalents and test concurrent writes.
4. Configure transaction boundaries, connection pooling, timeout/retry policy and foreign-key enforcement explicitly.
5. Use a PostgreSQL-specific Alembic migration path and test a real data cutover from a verified SQLite backup.
6. Add `DATABASE_URL` parsing and test the complete app, not merely the migrations, against PostgreSQL before claiming support.

## Testing

Install development test dependencies with `pip install -r requirements-dev.txt`.

```bash
python -m pytest -q
```

Optional DOM/frontend contract tests:

```bash
npm install
npm test
```

`jsdom` is a development-only dependency. The deployed application has no Node build or runtime dependency.

## Security and operational limitations

- Use HTTPS and `SESSION_COOKIE_SECURE=true` in production.
- Set a unique secret key and keep `.env` and private database files out of Git.
- Use Redis for multi-worker rate-limit coordination.
- Configure trusted proxy count only when the proxy chain is known and controlled.
- Public form endpoints need operational abuse monitoring and appropriate retention/deletion policies.
- Back up SQLite before migrations and test restore procedures.
- Legal pages remain placeholders and require qualified legal review before launch.
- Configure `SITE_URL` to the actual canonical domain before publishing the sitemap.
- Configure and test email delivery separately before claiming email notifications.

## Deployment checklist

- [ ] Set strong `SECRET_KEY` and production cookie settings.
- [ ] Use HTTPS and configure reverse proxy trust accurately.
- [ ] Back up and migrate the production database.
- [ ] Create admin credentials securely; do not hardcode them.
- [ ] Configure Redis for multi-worker rate limiting.
- [ ] Set `SITE_URL` to the real domain.
- [ ] Replace/review legal placeholders and publish privacy/retention terms.
- [ ] Configure monitoring, backups, restore drills and log retention.
- [ ] Test all public and admin workflows in the target deployment environment.
- [ ] Verify trainer consent and publication records before publishing any profile.

No deployment, commit or push is performed by this repository handoff.


## Stage 3 production tooling

- `wsgi.py` exposes `app` for Gunicorn: `gunicorn --workers 2 --bind 127.0.0.1:8000 wsgi:app`. Install `requirements-prod.txt` for Gunicorn.
- Set `SITE_URL` to the canonical HTTPS origin. `/sitemap.xml` and `/robots.txt` are generated by Flask; do not add static copies.
- `/healthz` performs a SQLite `SELECT 1` check and returns only generic health state.
- Create a consistent SQLite backup with `python scripts/backup_sqlite.py --destination backups/skillgrah-$(date +%F-%H%M%S).db`. The script uses SQLite's online backup API and refuses to overwrite an existing destination. Protect the backup directory.
- `deploy/nginx.conf.example` is a reference TLS reverse proxy configuration. It forwards one trusted proxy hop; configure `TRUSTED_PROXY_COUNT=1` only when this exact Nginx instance is the sole trusted proxy. Adapt forwarding headers if a CDN or load balancer is in front.

## Pre-launch checklist

### Engineering work in this repository

- [x] Strict self-hosted script and style CSP; no inline script/style attributes in maintained HTML templates.
- [x] Server-rendered category/skill metadata with canonical URLs and invalid-slug noindex.
- [x] Flask-generated sitemap and robots policy.
- [x] SQLite health check, Gunicorn WSGI entry point, Nginx example and online backup script.
- [ ] Full live Flask integration suite and browser DOM suite executed in an environment with dependencies installed.
- [ ] Deployment-specific TLS, proxy-chain and backup-restore rehearsal.

### Founder-supplied items

- [ ] Confirmed public Indore business email and phone number.
- [ ] Owned domain, DNS and valid TLS certificates.
- [ ] Final Privacy Policy and Terms reviewed by qualified legal counsel.
- [ ] First trainers genuinely reviewed, approved, consented and configured with public skill assignments.
- [ ] Final service pricing, availability and operational support commitments.

Engineering implementation does not establish legal compliance, trainer verification, business contact validity or production availability.
