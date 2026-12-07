# Relay Desk V1.2

**A bilingual IT helpdesk application for tracking support requests and reviewing AI-assisted troubleshooting.** Built with Flask and SQLite as a junior IT support portfolio project.

![Dashboard showing ticket statistics and recent requests](screenshots/dashboard.jpg)

## What it does

- Create, edit, view, and delete tickets; track category, priority, and status.
- Search and combine category, priority, and status filters.
- View dashboard counts, interactive Chart.js status and category charts, and recently updated tickets.
- Switch between English and German, light and dark themes, and expanded or collapsed navigation; use the responsive interface on desktop or mobile.
- Explore 15 fictional demo tickets across common IT support scenarios.
- Try a passwordless isolated demo with fictional tickets and simulated AI; each browser session receives its own temporary database and never calls OpenAI.
- Sign in with a locally created account; passwords are stored as hashes, and state-changing forms have CSRF protection.
- Request AI-generated ticket analysis, review and edit numbered troubleshooting steps, and apply the results explicitly. A local troubleshooting guide remains available without AI.

## Screenshots

| Ticket management | AI Copilot |
| --- | --- |
| ![Searchable ticket list](screenshots/tickets.jpg) | ![Ticket details and editable AI review form](screenshots/ai-assistant.jpg) |

![Dashboard in dark mode](screenshots/dark-mode.jpg)

Screenshots use a separate fictional demo database; the AI response shown is mocked. Names and support scenarios are fictional.

## Technology stack

- **Backend:** Python, Flask, SQLite, Flask-WTF, Flask-Limiter
- **Frontend:** HTML, CSS, JavaScript, Jinja and Chart.js 4.4.7
- **AI:** official OpenAI Python SDK and Responses API
- **Testing:** pytest

## Architecture

```text
Browser (Jinja-rendered HTML, CSS, JavaScript)
    │  session cookie + CSRF-protected requests
    ▼
Flask application ───── SQLite (tickets, reviewed assistance, users)
    │
    └── OpenAI Python SDK ── Responses API (optional, server-side only)
```

The Flask application renders the interface and validates ticket input. SQLite stores tickets, reviewed assistance, and password hashes. The assistant sends the ticket title and description to OpenAI; its structured result is shown in an editable review form. Nothing is saved until the user applies the reviewed suggestions. The application does not send the customer-response draft.

## Quick start

**Requirements:** Python 3.10+ and pip. AI analysis additionally requires an OpenAI API key, an available compatible model, and API access. API use may incur charges.

```bash
git clone https://github.com/YOUR-USERNAME/relay-desk.git
cd relay-desk
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # Windows: copy .env.example .env
```

Open `.env` in a local editor. Set a random `SECRET_KEY` (generate one with `python -c "import secrets; print(secrets.token_hex(32))"`). For AI, add your own `OPENAI_API_KEY` and set `OPENAI_MODEL` to a model available to your API account. **Never commit or share `.env` or your keys.** AI is optional; the local guide works without a key.

```bash
flask --app app seed
flask --app app create-user
flask --app app run
```

You can also select **Try Demo** on the sign-in page to explore without an account or API key. Demo changes are isolated per session, demo AI is simulated, and signing out deletes its database. Inactive demo databases expire after 30 minutes and are cleaned up during demo activity and health checks; demo state and step-completion checkboxes are not permanent.

Create a username and password when prompted (minimum 12 characters). To set a new password later, run `flask --app app reset-password --username YOUR_USERNAME`; the password is requested without echo. There are no default credentials. Visit <http://127.0.0.1:5000> and sign in. The SQLite database is created on first run. Seed adds 15 tickets only if the database is empty; it will not overwrite existing tickets. Set `DATABASE_PATH` to choose another database location. Existing V1.0 databases receive an additive migration at startup; back up the database before upgrading.

## OpenAI integration

1. On a fictional ticket, choose **Analyze ticket**. The browser sends the request to Flask, never the API key.
2. The server sends only the title and description to the OpenAI Responses API using the official Python SDK. The requester field is not included.
3. Structured output provides a suggested category, priority, summary, troubleshooting steps, and customer-response draft in the selected interface language.
4. Review and edit the fields, then select **Apply reviewed suggestions** to save them. The category and priority are updated; the summary, steps, and response are saved with the ticket.

The SDK uses a 25-second timeout and no automatic retries. If the key is missing or the API fails, the interface displays an error and the category-based local guide remains available. Ticket text is treated as untrusted input, and structured fields are validated. These measures do not eliminate prompt injection or guarantee accurate advice; review every suggestion.

**Use fictional data only.** Ticket titles and descriptions are transmitted to OpenAI when analysis is requested. Do not include real personal information, credentials, or confidential material.

## Tests

```bash
pytest -q
```

The suite contains **26 automated tests** and uses temporary databases and a mocked OpenAI SDK; no API key or network request is required. Coverage includes CRUD, filtering, dashboard, language selection, authentication, CSRF, rate limiting, AI review and saving, and failure handling.

## Deploy a public demo on Render

The included `render.yaml` configures a **free**, single-instance Python web service. This is a public portfolio demo; it is not intended for real support data or as a production service for an organization.

1. Push the committed changes to your GitHub repository using HTTPS:
   ```bash
   git push origin main
   ```
2. In Render, choose **New → Blueprint**, connect the GitHub repository, and select the `render.yaml` in the repository root. Review the settings before creating the service. Select the **Free** plan; do not attach a paid disk or service.
3. The Blueprint uses these values:

   | Setting | Value |
   | --- | --- |
   | Runtime / plan | Python / Free |
   | Build command | `pip install -r requirements.txt` |
   | Start command | `gunicorn --bind 0.0.0.0:$PORT --workers 1 --threads 1 --timeout 30 app:app` |
   | Health check | `/health` |
   | `PYTHON_VERSION` | `3.12.8` |
   | `PUBLIC_DEMO_ONLY` | `true` |
   | `FLASK_DEBUG` | `0` |
   | `SECRET_KEY` | Generated by Render; keep it private and stable |
   | `PORT` | Supplied by Render; do not hardcode it |

4. Deploy and visit the service URL. Select **Try Demo** to open a fictional workspace. The public deployment disables full-access login and uses simulated AI only, even if an OpenAI key is accidentally configured. Do not add an OpenAI key or private database to Render.

The app requires a `SECRET_KEY` in public mode and uses Secure, HttpOnly, SameSite=Lax session cookies. The Blueprint generates a stable secret once and retains an existing value on subsequent syncs; verify `SECRET_KEY` is set in the Render dashboard and do not rotate it on each deploy. Rotating it invalidates existing cookies. Render mode trusts one forwarded HTTPS scheme header from its edge proxy (not forwarded IP or host); do not expose the Gunicorn port directly or enable that trust behind an untrusted proxy. Dynamic pages and CSRF errors send `Cache-Control: no-store`; stale forms require a fresh page and are never retried automatically. Sessions expire after 30 minutes. Demo databases are separate per browser session, limited to 30 tickets and 100 simultaneous files per instance, and cleaned up after 30 minutes of inactivity on subsequent demo requests or health checks. Demo creation is limited to 3 requests per minute and general public routes to 120 per minute. Limits and the lock are local to one instance; keep **one worker and one instance**. The limiter uses the remote address seen by Flask, which may be a Render proxy, so visitors may share limits. Do not trust forwarded IP headers without configuring verified proxy hops. The in-memory limiter resets on restart and does not provide distributed or DDoS protection.

Render's filesystem is ephemeral: demo data is lost on restart, redeploy, or free-instance spin-down. An old cookie then receives an expired-workspace response; return to the login page and start a fresh demo. Demo state is not a backup or persistent storage. Free services can spin down after inactivity and have cold starts. Review Render's current free-tier usage limits before deploying; no paid services are required by this configuration.

Private local mode continues to support password login and real OpenAI calls as described above. Keep private data and credentials off the public deployment. The code also enables demo-only mode automatically when Render sets `RENDER=true`; production debug mode is disabled in this mode.

## Security and deployment limitations

This is a local portfolio demonstration, **not a production deployment**. All signed-in users have the same access; there are no roles, audit trail, password reset, account management interface, or multi-factor authentication. CSRF protection and password hashing are provided, but production use requires a security review and additional controls. AI output may be incorrect or influenced by ticket content. The recent activity panel shows latest ticket updates rather than an audit history, and step-completion checkboxes do not persist.

The default rate limiter stores counters in memory, per process. Public Render mode intentionally uses a single worker and instance. For multiple workers, use a shared Flask-Limiter-compatible backend via `RATELIMIT_STORAGE_URI` and install the appropriate client. Before deployment, configure HTTPS and secure cookies, a stable secret, reverse-proxy and trusted-IP handling, production WSGI hosting, authorization, backups, audit logging, monitoring, dependency maintenance, and an appropriate data-handling policy. The Flask development server is for local use only. Never publish `.env`, databases, credentials, or logs containing sensitive data.

## Project layout

```text
app.py             Flask routes, authentication, SQLite, demo data
ai_service.py      OpenAI integration and structured output validation
templates/         Jinja views
static/            CSS and JavaScript
tests/             pytest suite
screenshots/       fictional demo screenshots
.env.example       configuration template without secrets
```
