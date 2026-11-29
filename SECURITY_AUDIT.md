# Security Audit — Agent Evals

**Date:** 2026-11-29 · **Scope:** backend (FastAPI), frontend (React/Vite), dependencies, configuration, stored data.
**Result:** all issues found were fixed except the items under "Still open". 54/54 tests pass, `npm audit` and `pip-audit` report no known vulnerabilities.

## Checklist

| Area | Status | Notes |
| :--- | :--- | :--- |
| API keys hidden | ✅ | `OPENAI_API_KEY` is read only on the server, never sent to the browser. Scan of every source file found no hard-coded keys, tokens or private keys. LLM provider error bodies are no longer saved into publicly viewable trial data. |
| Environment variables | ✅ | All secrets come from env vars or `.env` (git-ignored). `.env.example` documents every setting, with no real values. |
| Authentication | ✅ | Signed bearer tokens (HMAC-SHA256, 24h expiry). No anonymous-admin fallback. Signing key from `AUTH_SECRET_KEY` (32+ chars), else random per process. Tokens stop working when the user's password changes. |
| Admin routes / access control | ✅ | Every write endpoint checks the role (table below). Reads are public by design (it's a demo dashboard). |
| Password hashing | ✅ | PBKDF2-HMAC-SHA256, **600,000 iterations** (OWASP), random 16-byte salt, constant-time compare. Old 100k hashes are upgraded on next login. Unknown usernames take the same time as wrong passwords. |
| Default passwords | ✅ | Removed. Set via `ADMIN_PASSWORD` / `REVIEWER_PASSWORD` / `DEMO_USER_PASSWORD`, else random and logged once. Accounts still on the old hard-coded passwords are rotated automatically. |
| Input validation / sanitizing | ✅ | Every request body has length limits and enums where values are fixed. Free text is stripped of HTML and escaped before storage. |
| XSS | ✅ | React escapes all output; there are no `dangerouslySetInnerHTML`/`innerHTML`/`eval` uses. Strict CSP (`script-src 'self'`, `object-src 'none'`). |
| Rate limiting | ✅ | 120 req/min per IP for the API, 15/min for login in a separate bucket. 429 responses keep security headers. |
| CORS | ✅ | Exact-origin allowlist (`ALLOWED_ORIGINS`), `*` refused at startup, no credentials, only the methods/headers used. |
| Security headers | ✅ | CSP, HSTS, `X-Frame-Options: DENY`, `nosniff`, `Referrer-Policy`, `Permissions-Policy`, COOP/CORP, `Cache-Control: no-store` on API. `X-XSS-Protection: 0` per current guidance. |
| Debug mode | ✅ | `debug=False`. Unhandled errors return a generic message; details go to server logs only. API docs (`/docs`, `/openapi.json`) off unless `ENABLE_API_DOCS=true`. Dev server binds to `127.0.0.1`. |
| Exposed files | ✅ | Only `frontend/dist` is served. Probed `.env`, the database file, path-traversal variants, source files and docs: all 404. No source maps in the build. |
| Database | ✅ | All queries go through the SQLAlchemy ORM (parameterized), no raw SQL built from input. DB file is outside the served folder and git-ignored; on Linux/macOS it is set to owner-only (0600). Public chat runs in a rolled-back sandbox. |
| Dependencies | ✅ | Removed unused `litellm`, `pandas`, `statsmodels`, `aiosqlite`, `pydantic-settings`. Test tools moved to `requirements-dev.txt`. Fixed vulnerable `certifi` (PYSEC-2026-4320) and `opentelemetry-api` (CVE-2026-126360) in your Python install. Frontend packages updated to latest patch/minor. |
| Git history secrets | ⚠️ N/A | This folder is **not a git repository**, so there is no history to scan. The current files were scanned instead (clean). |

## Who can do what

| Endpoint | Access |
| :--- | :--- |
| All `GET` endpoints, `GET /api/reports/export-jsonl` | Public |
| `POST /api/agent/chat` | Public, sandboxed (changes never saved) |
| `POST /api/auth/login` | Public, rate-limited |
| `GET /api/auth/me` | Any signed-in user |
| `POST /api/runs` (mock), `PATCH /api/trials/{id}/annotate`, `POST /api/candidates/create-regression`, `POST /api/simulation/run`, `PATCH /api/simulation/traces/{id}/review` | Reviewer or admin |
| `POST /api/runs` with `use_mock: false` (spends API credits), `POST /api/candidates/promote`, `POST /api/auth/register` | Admin |

## Agents & datasets (added later)

- Only admins can add, test or delete agents, or start live runs; reviewers can upload datasets.
- Agent keys are referenced by **environment variable name only** (must end in `_API_KEY`/`_TOKEN`, not `AUTH_*`), so a key never lands in the database and an agent can't be pointed at the app's own secrets.
- Agent endpoints must be `http(s)`, have no credentials in the URL, and can't target link-local/metadata/reserved addresses (checked at save time and again on every call after DNS). Redirects are not followed; replies over 2 MB or past the timeout are cut off.
- Dataset uploads are validated line by line, capped at 2 MB / 2,000 tasks; all request bodies are capped at 3 MB.
- Every evaluation trial on the built-in dataset now runs in a rolled-back sandbox (previously writes leaked between trials).
- Accepted risk: agents may target localhost/private networks so you can test local agents. Keep admin accounts trusted.

## Still open (your decision or outside the code)

1. **Public read access.** Anyone can view runs, trajectories and export them. The data is fictional seed data, so this is fine for a portfolio demo. If you ever load real customer data, put the `GET` endpoints behind sign-in.
2. **Tokens live in `sessionStorage`.** That's standard for bearer tokens, but if an XSS bug were ever introduced, a script could read the token. The strict CSP makes that much harder. HttpOnly cookies would remove the risk but need CSRF protection.
3. **Rate limiting is in memory, per process.** With several server processes, each counts separately. Use a shared store (e.g. Redis) if you scale out.
4. **No account lockout or audit log** of who changed what. Fine for a demo; add both before real use.
5. **Before deploying:** set `AUTH_SECRET_KEY`, the three passwords, HTTPS, and `--forwarded-allow-ips` for your proxy (see README section 7).
6. **Other packages in your global Python** (e.g. `litellm`, `poetry`) are no longer used by this project but were left installed, since other projects may use them. A virtual environment for this project would keep it isolated.

No audit can guarantee a system has zero vulnerabilities. This one covers the issues listed above, each with a test or a live check.
