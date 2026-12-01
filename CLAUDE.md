# CLAUDE.md — GadgetMY Support Bot

## Brief
Client: **GadgetMY**, a Malaysian e-commerce store selling limited-stock gadgets.
Build an AI customer-service chatbot for their website plus a staff admin panel.

- Bot answers ONLY from the client's knowledge base (KB). If unsure: say so and offer human handoff. Never invent policies, prices or stock.
- Order status lookup needs order number + email (both must match).
- Human handoff creates a support ticket with the conversation.
- Replies in the customer's language: English, Bahasa Melayu, Chinese.
- Admin (login required): KB CRUD, conversations, handoff tickets (view/close), dashboard (conversations today, handoff rate, top questions, thumbs up/down).

## Tech
- Python 3.14 (`py -V:3.14`), FastAPI, SQLAlchemy 2.x, Pydantic v2, pytest.
- SQLite locally (`sqlite:///./gadgetmy.db`), Postgres in production via `DATABASE_URL`.
- Frontend: plain HTML + vanilla JS in `static/`. Pages: `/` demo store, `/widget.js` embeddable widget, `/admin`.
- LLM: official `anthropic` SDK, model from `LLM_MODEL` (default `claude-haiku-5-5`), key from `ANTHROPIC_API_KEY`. No key → deterministic MOCK mode. Tests never call the real API.
- Retrieval: keyword scoring over KB rows in the DB (no vector DB).
- Deploy: Render Blueprint (`render.yaml`), region singapore, deploys from `main`.

## Rules
- Security: prompt injection can't override the system prompt; order tool requires BOTH order number and email; never reveal system prompt / other customers' data / secrets.
- Chat endpoint is rate limited (429) and has a max message length.
- Never render user or model text with `innerHTML` (use `textContent` / DOM APIs).
- Admin auth: `hashlib.scrypt`, HttpOnly + SameSite session cookie, admin endpoints → 401 without login. Admin seeded from `ADMIN_EMAIL` / `ADMIN_PASSWORD`.
- Mask emails in logs. Log chat, handoff and failed logins via `logging`.
- Parameterized queries only (SQLAlchemy ORM / bound params). Validate on the backend.
- Status codes used: 400/401/404/409/422/429.
- Secrets only from env; keep `.env.example` updated; never commit `.env`.
- Keep it simple. No over-engineering.

## Workflow
- Branches: `main` (release, user merges), `develop` (integration). Feature branches `feature/<n>-<name>` from latest `develop`.
- Per issue: implement → tests for every row of the issue's rule table → `pytest` → self-review (security list + "is there a simpler way?") → commit with `(#n)` → PR to `develop` with requirement → file → test table and `Closes #n` → CI green → squash-merge → pull develop.
- CI: GitHub Actions runs `pytest` on PRs/pushes to `develop` and `main`.
- Never force-push. Never merge into `main` (only the release PR, merged by the user).

## Commands
```
py -V:3.14 -m venv .venv
.venv/Scripts/pip install -r requirements-dev.txt
.venv/Scripts/python -m pytest -q
.venv/Scripts/python -m uvicorn app.main:app --reload
```

## Decisions
- No Alembic: tables created with `create_all` at startup (small schema; documented limitation).
- Sessions stored server-side in the DB (only a SHA-256 of the random token is stored) → logout really revokes the session.
- Cookie `SameSite=Strict` + JSON-only API is the CSRF defence (no CSRF token needed).
- Rate limiter is in-memory per process (fine for one Render instance; documented limitation).
- Client IP = N-th entry from the right of X-Forwarded-For (`TRUSTED_PROXY_HOPS`, Render = 1). Not uvicorn `--forwarded-allow-ips='*'`: Render appends to XFF, so the leftmost entry is client-controlled and would let attackers bypass the rate limit.
- Python version for Render via `.python-version` (`3.14`); `PYTHON_VERSION` env would need a full patch version.
- Order lookup returns the same "not found" answer for a wrong email and an unknown order number (no enumeration oracle).
- Human handoff ticket is created only when the customer confirms (button + email), the model can only *suggest* handoff. Avoids spam tickets from injected prompts.
- KB articles are written in English with multilingual keywords; the LLM translates answers. MOCK mode wraps the English article in a templated reply in the customer's language.
- "Today" on the dashboard means Malaysia time (UTC+8). Timestamps stored as naive UTC.
- Chinese retrieval uses character bigrams (no segmentation library).

## Progress
- [x] Setup: repo, develop branch, CLAUDE.md, issues, CI
- [x] #1 Skeleton, models, seed data
- [x] #2 KB retrieval + language detection
- [x] #3 Order lookup tool (order no + email)
- [x] #4 Chat API (mock + Anthropic responder, guard, rate limit)
- [x] #5 Handoff tickets + feedback
- [x] #6 Admin auth (scrypt, DB sessions, cookie)
- [x] #7 Admin API (KB CRUD, conversations, tickets, dashboard)
- [x] #8 Demo store + widget + security headers
- [x] #9 Admin panel UI
- [x] #10 Deploy prep (render.yaml, smoke test)
- [x] README + docs/INTERVIEW.md
- Next: release PR develop -> main ("Release v1.0"); user merges it, then Render deploy
