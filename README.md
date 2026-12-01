# AgentDesk

Multi-tenant AI customer support platform. When a company uploads its documents, AgentDesk becomes that company's support assistant: answers come only from that company's data, and nothing of one company is visible to another.

Built on Django with tool-calling agents (Support / Manager / Risk), RAG over ChromaDB, CSV product/order import, and a live company admin dashboard (SSE).

## Stack

- Python 3, Django, Django auth
- MySQL 8.0 (SQLite is fine for local development)
- ChromaDB (one collection per company)
- Anthropic API for LLM tool calling (no LangChain)
- pypdf / reportlab for policy PDFs

## Setup

```bash
python -m venv env
# Windows:
.\env\Scripts\Activate.ps1
# macOS / Linux:
# source env/bin/activate

pip install -r requirements.txt
copy .env.example .env   # or: cp .env.example .env
# Edit .env: set SECRET_KEY and ANTHROPIC_API_KEY (and MySQL vars if used)

python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

Open http://127.0.0.1:8000/ and sign in with a demo account below.

**Stop `runserver` before `rebuild_kb` or `seed_demo`.** Those commands rewrite Chroma and seed files; a running server holding the Chroma client can lock or corrupt the store on Windows.

## Demo logins

Created by `python manage.py seed_demo` (password for all: `DemoPass123!`):

| Role | Company | Username |
|------|---------|----------|
| Company Admin | CoolBreeze AC | `admin_co1` |
| Customer | CoolBreeze AC | `customer_co1_1`, `customer_co1_2` |
| Company Admin | FrostPeak Cooling | `admin_co2` |
| Customer | FrostPeak Cooling | `customer_co2_1`, `customer_co2_2` |

## Tests

```bash
python manage.py test
```

Tests use temporary `MEDIA_ROOT`, seed documents, and Chroma directories. They must not write into the real `media/` or `support/documents/` trees.

## Acceptance checks

Manual and scripted acceptance notes live in `docs/ACCEPTANCE.md`.

```bash
python scripts/run_acceptance_checks.py
```

## Live dashboard (SSE)

Company admin **Live Conversations** uses Server-Sent Events.

**Run a single process only** (`python manage.py runserver` with one worker). In-memory SSE subscribers are not shared across processes, so multi-worker deployments will not fan out live events correctly.

SSE is filtered by company on the server; one company's events never go to another company.

## Useful commands

```bash
python manage.py seed_demo
python manage.py rebuild_kb --company <id>
python manage.py tune_similarity_threshold
python manage.py check
```

## Known limits

- SSE live updates require a single server process.
- Stop `runserver` before `seed_demo` or `rebuild_kb` (especially on Windows).
- Refund decisions record status only; no money is moved.
- RAG returns "nothing found" below `SIMILARITY_THRESHOLD` (default `0.37`); Alex must not invent policy.
- Max 6 tool steps per customer message; chat history capped at the last 20 messages.
- PDF upload: real PDF, max 10 MB, max 100 pages, readable text, not password protected, no duplicate hash per company.
- CSV import: max 5000 rows per file; all-or-nothing per import transaction.
- Login lockout after 5 failed attempts for 5 minutes; sessions expire after 2 hours.
- Chroma telemetry noise may still appear in test output; `numpy<2` is pinned to avoid NumPy 2.0 `np.NaN` breakage with the current Chroma build.
