# GadgetMY Support Bot

An AI customer-service chatbot for **GadgetMY**, a (simulated) Malaysian e-commerce store selling limited-stock gadgets, plus a staff admin panel.

The support team was overwhelmed by the same questions again and again: shipping, warranty, returns, order status. This bot answers those from the store's own knowledge base, checks order status securely, and hands off to a human when it isn't sure.

## What it does

**For customers** (chat widget on the store page, works in English, Bahasa Melayu and 中文):
- Answers **only** from the client's knowledge base (KB). If the KB doesn't cover a question, it says it isn't sure and offers a human. It never invents policies, prices or stock.
- Checks order status with **order number + email**. Both must match.
- "Talk to a human": the customer leaves an email and a support ticket is created with the full conversation attached.
- 👍 / 👎 feedback on every answer.

**For staff** (`/admin`, login required):
- Dashboard: conversations today, handoff rate, open tickets, top questions, unanswered questions, thumbs up/down.
- Knowledge base editor (create / edit / publish / delete). The bot uses changes immediately.
- Conversation transcripts and handoff tickets (view / close).

## Architecture

```mermaid
flowchart LR
    subgraph Browser
        W["Chat widget<br/>/widget.js"]
        A["Admin panel<br/>/admin"]
    end
    subgraph "FastAPI app"
        C["/api/chat<br/>rate limit · validation"]
        R["Retrieval<br/>keyword scoring"]
        L["Language detect<br/>en / ms / zh"]
        B{"Responder"}
        M["Mock responder<br/>templates (no key)"]
        AN["Anthropic responder<br/>Claude + tools"]
        G["Output guard<br/>canary + secrets"]
        T["Tool: lookup_order<br/>order no. AND email"]
        H["/api/chat/.../handoff<br/>ticket"]
        AD["/api/admin/*<br/>scrypt login · session cookie"]
    end
    DB[("SQLite (local)<br/>Postgres (Render)")]
    CL["Claude API"]

    W --> C --> L --> R --> B
    B --> M
    B --> AN --> CL
    AN --> T --> DB
    M --> T
    AN --> G
    R --> DB
    C --> DB
    W --> H --> DB
    A --> AD --> DB
```

Request flow for one chat message:
1. `POST /api/chat`: rate limit per IP (429), max 1000 chars (422), blank (400), unknown conversation (404).
2. Detect the language and search the KB (keywords ×3, title ×2, content ×1; Chinese uses character bigrams; weak matches are dropped).
3. Responder:
   - **Anthropic mode** (`ANTHROPIC_API_KEY` set): fixed system prompt with the rules. KB articles and customer text go into the user turn as tagged, escaped *data*. Tools are `lookup_order` and `suggest_human_handoff`, run in a bounded tool loop (4 rounds).
   - **Mock mode** (no key): deterministic keyword logic and templates in the customer's language. Tests and CI use this mode.
4. Output guard: a reply that contains the system-prompt canary or a secret is replaced with a refusal.
5. Messages are stored. The log line records metadata only: no message text, and emails are masked.

## Project layout

```
app/
  main.py         app factory, security headers, static pages
  config.py       settings from env
  models.py       SQLAlchemy models    seed.py  KB + demo orders + admin
  retrieval.py    keyword KB search    lang.py  en/ms/zh detection
  bot.py          mock + Anthropic responders, system prompt, tools, output guard
  orders.py       order lookup tool (both fields must match, allow-listed fields)
  chat_api.py     /api/chat, handoff, feedback
  admin_auth.py   login/logout/me, scrypt, sessions
  admin_api.py    KB CRUD, conversations, tickets, dashboard
static/           index.html (demo store), widget.js/.css, admin.html/.js/.css
scripts/smoke_test.py
tests/            115 tests (pytest), no real API calls
render.yaml       Render Blueprint
```

## Run locally

Requires Python 3.14 (Windows: `py -V:3.14`).

```bash
py -V:3.14 -m venv .venv                      # macOS/Linux: python3.14 -m venv .venv
.venv/Scripts/pip install -r requirements-dev.txt   # macOS/Linux: .venv/bin/pip
cp .env.example .env                          # optional: edit values
```

Start the server. The app reads real environment variables, not the `.env` file, so export the values or pass them inline:

```bash
DATABASE_URL=sqlite:///./gadgetmy.db ADMIN_EMAIL=admin@gadgetmy.local ADMIN_PASSWORD=change-me-please-123 \
  .venv/Scripts/python -m uvicorn app.main:app --reload
```

- Store + widget: http://localhost:8000/
- Admin: http://localhost:8000/admin
- Health: http://localhost:8000/health (`llm_mode` shows `mock` or `anthropic`)

Set `ANTHROPIC_API_KEY` to use Claude (model from `LLM_MODEL`, default `claude-haiku-5-5`). Without a key the app runs in mock mode.

> Tip: if your shell already has a global `DATABASE_URL` (for example, from another project), it takes precedence. Set it explicitly as shown above.

Run the tests:

```bash
.venv/Scripts/python -m pytest -q
```

Demo data: orders `GMY-10001` / `aisyah@example.com` (shipped), `GMY-10002` / `weiming@example.com` (processing), `GMY-10003` / `rajesh@example.com` (delivered), `GMY-10004` / `bob@example.com` (cancelled).

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `DATABASE_URL` | `sqlite:///./gadgetmy.db` | `postgres://…` URLs are converted to the psycopg driver |
| `ANTHROPIC_API_KEY` | empty | Empty = mock mode |
| `LLM_MODEL` | `claude-haiku-5-5` | Claude model id |
| `ADMIN_EMAIL` / `ADMIN_PASSWORD` | empty | Seeds the admin user (password ≥ 12 chars) |
| `COOKIE_SECURE` | `false` | `true` in production (HTTPS) |
| `ALLOWED_ORIGINS` | empty | Other sites allowed to embed the widget (CORS, no credentials) |
| `CHAT_RATE_LIMIT` / `LOGIN_RATE_LIMIT` | `20` / `10` | Requests per minute per IP |
| `TRUSTED_PROXY_HOPS` | `0` | Reverse proxies that append to `X-Forwarded-For` (Render: 1) |

## Embed the widget on another site

```html
<script src="https://YOUR-APP.onrender.com/widget.js" defer></script>
```

Add that site's origin to `ALLOWED_ORIGINS`.

## Deploy to Render

1. Merge `develop` into `main` (the release PR).
2. In Render, go to **New → Blueprint**, select this repo, and Render reads `render.yaml`. It creates a free web service and a free Postgres database in Singapore.
3. Paste the secrets when Render asks for them: `ADMIN_EMAIL`, `ADMIN_PASSWORD` (≥ 12 chars) and, optionally, `ANTHROPIC_API_KEY`.
4. Click **Apply** and wait for the deploy to finish. Then run:

```bash
python scripts/smoke_test.py https://YOUR-APP.onrender.com
```

The smoke test checks health, a chat answer, the 422 on an over-long message and the 401 on admin endpoints.

## Security

| Threat | Control |
|---|---|
| Prompt injection (customer or KB text) | Fixed system prompt; user and KB text sent only as escaped, tagged data; the model can only *suggest* a handoff; output guard with a canary |
| Leaking other customers' orders | Tool needs order number **and** email in one parameterized query; the same "not found" for both failure cases; allow-listed fields only (no address) |
| Brute force / abuse | Per-IP rate limits on chat and login (429); the client IP comes from trusted proxy hops only |
| XSS | No `innerHTML` anywhere (enforced by a test); strict CSP with no inline scripts; `nosniff`, `frame-ancestors 'none'` |
| Session theft / CSRF | scrypt password hashes; random session token in an HttpOnly, SameSite=Strict, Secure cookie; only the SHA-256 of the token is stored; logout revokes the session |
| User enumeration | Same 401 for unknown email and wrong password, and the same scrypt cost for both |
| Secrets / PII in logs | Secrets come only from env; emails are masked; chat logs record metadata, not message text |

## Known limitations and next steps

- **Rate limiter is in-memory**, per process. With more than one instance, move it to Redis.
- **No migrations**: tables are created with `create_all`. Add Alembic before the schema changes in production.
- **Keyword retrieval** misses synonyms and typos. Next step: Postgres full-text search, then embeddings (pgvector) if the KB grows.
- **Mock mode** wraps the English KB article in a reply template in the customer's language. Real translation needs Anthropic mode.
- **Language detection** is heuristic. Very short or mixed-language messages may get the wrong language.
- **Tickets are not emailed**: staff see them in the admin panel. Next step: email or helpdesk integration (for example, Zendesk or Freshdesk).
- **Single admin role** with no password reset flow and no audit log.
- **Render free tier**: the service sleeps when idle (cold start of about 30–60 s), and free Postgres instances are time-limited. Check Render's current terms.
- **No streaming**: replies arrive in one piece. Streaming would improve perceived speed in Anthropic mode.
- **Evaluation**: add a small eval set of real customer questions to measure answer quality and handoff rate before going live.
