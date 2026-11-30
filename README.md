# AgentDesk

Multi-tenant AI customer support platform (CoolBreeze / AgentDesk FYP).

## Stack

- Django, MySQL (SQLite for early development)
- ChromaDB per-company knowledge base
- Tool-calling support / manager / risk agents

## Live dashboard (SSE)

The company admin **Live Conversations** page and conversation detail views use Server-Sent Events (SSE) for live updates.

**SSE works in one server process only.** The in-memory subscriber maps in `support/event_queue.py` are not shared across workers. Run a single `runserver` / single process for live updates. Multi-process or multi-worker deployments will not fan out events between processes.

Company isolation: each SSE connection is scoped on the server to the admin's company (`for_company` + company subscriber channel). One company's events are never sent to another company's connection.

## Quick start

```bash
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

Company admin demo logins are printed by `seed_demo`.
