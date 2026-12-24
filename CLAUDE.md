# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Current state

Stages 0 through 4 are implemented, and stage 5's backend is (see the plans in `docs/superpowers/plans/`): Himalayas, Remotive, LinkedIn and Indeed, and the profile search that drives them (`pipeline.search.run_search`). Saved searches and the conversation backend are done too: a search is a profile with its own preferences, matches and conversation (`pipeline/searches.py`, `pipeline/conversation.py`), reached through `jobscout search` and `POST /searches/{id}/run`. Scheduled ingest has no search terms, so it never reaches the scraped sources. The stage 5 web page is done too (static HTML served by FastAPI, `src/jobscout/web/`), the conversational interface in `docs/superpowers/specs/2026-11-07-chat-interface-design.md`: stage 5 is complete apart from Jooble, which is deferred. Stage 6 is done: Postgres is supported (the suite runs on it in CI via `TEST_DATABASE_URL`) and `docker-compose.yml` runs the app plus Postgres 24h, published on `127.0.0.1:8000` only (`docs/superpowers/specs/2026-11-11-stage-6-docker-postgres-design.md`). `SOURCES` defaults to `himalayas,remotive,linkedin,indeed,github` (`github` reads the open issues of Brazilian job repos, a catalogue with no key; `docs/superpowers/specs/2026-11-12-brazil-sources-design.md`); Arbeitnow stays registered but off by default (a catalogue with no search). The design source of truth is `docs/superpowers/specs/2026-09-19-jobscout-design.md`; `job-radar-contexto.md` is the original Portuguese brainstorm.

## What the project is

**JobScout**: an open-source Python agent that continuously collects tech job postings from public job-board APIs and, for LinkedIn and Indeed only, by scraping through JobSpy (the sole scraping path; never write a scraper in this repo), matches them against a user's profile with embeddings + an LLM that explains its score, and notifies on good matches. It is a junior AI Engineer portfolio centerpiece, so LangGraph, semantic matching, multi-provider LLM support, and engineering practice (TDD, CI, contributor docs) matter as much as the feature.

## Decisions already made (do not reopen without the user)

- Package `jobscout`, src-layout at repo root (`src/jobscout/`), `uv` + `ruff` + `pytest`, Python 3.12, MIT.
- Single fixed user, and **everything stays keyed by `user_id`**; `api/deps.py::get_current_user()` returns it. **Auth and multi-user were dropped on 2026-11-11** (self-hosted, single-user): do not propose them. Protection is by binding to localhost by default; exposing the app is the operator's job (reverse proxy or tunnel, documented in the README).
- **Operator config (env, `Settings`) is strictly separate from user preferences (DB).** Never put LLM keys, DB URLs, or intervals in user tables; never put job-search preferences in env.
- SQLModel; SQLite by default, Postgres via `DATABASE_URL`. Embeddings stored as bytes — no vector DB.
- LLM and embeddings via LangChain abstractions, provider chosen by env. Chat takes one `LLM_API_KEY` from any provider (google, openai, anthropic, groq, deepseek; ollama keyless), detected from the key prefix unless `LLM_PROVIDER` says otherwise, with a cheap default model per provider (`LLM_MODEL` overrides); all in `matching/llm.py`. Embeddings are separate (`EMBEDDING_PROVIDER`, default Gemini via `GOOGLE_API_KEY`), since most chat providers have none. No direct vendor SDK calls.
- **LangGraph is used only for the per-job matching graph** (`matching/graph.py`): embed → prefilter by cosine similarity → LLM structured evaluation → decide. The prefilter's conditional edge must skip the LLM for low-similarity jobs. Collection, dedup, and notification are plain Python in `pipeline/`.
- APScheduler inside the FastAPI lifespan (no Celery/Redis).
- Interface is FastAPI + Typer CLI, plus a page of static HTML/CSS/JS served by FastAPI (replaced Reflex on 2026-10-22; see `docs/superpowers/specs/2026-10-22-stage-5-sources-and-dashboard-design.md`).
- Notification channel is e-mail over SMTP (stdlib `smtplib`), chosen in stage 4 as the first channel; *sending* always goes through the `Notifier` protocol, never a concrete channel. Rendering is the channel's own business: `render_digest` lives in `notifiers/email.py` and callers import it from there.
- Distribution is self-hosting only. The hosted demo (quotas, BYOK) was dropped on 2026-10-23: do not propose it.
- English for code, comments and docs. The README also exists in pt-BR and es (`README.pt-BR.md`, `README.es.md`): change the three together. Long guides live in `docs/*.md`, in English only.
- Never credit an AI tool in commits or pull requests (no `Co-Authored-By`, no "Generated with").

## UI

- Read `src/jobscout/web/design/DESIGN.md` before any UI work. The page is plain HTML/CSS/ES modules under `src/jobscout/web/`, with no framework and no build step.
- Tokens only (`var(--...)` from `design/tokens.css`, `js-*` classes from `design/components.css`); never a literal colour or size. Every screen must work in both themes (dark is the default).
- Copy lives in `web/locales/*.json`, in English and pt-BR; the conversational-page spec's English+pt-BR rule overrides DESIGN.md's pt-BR-only line.

## Architecture rules

Dependencies point only downward: `sources` (HTTP → `RawJob`, no DB) · `matching` (no HTTP, no sources) · `notifiers` (depend only on `config` and `models`) · `pipeline` (the only composer: ingest/upsert, filters, liveness, matching, repair, run) · `api`, `cli` and `scheduler` (APScheduler jobs; `scheduler.py` sits beside `api`/`cli`) are thin shells over `pipeline`. Adding a job board must be one file in `sources/` plus one fixture-based test; the generic contract test in `tests/` runs against every registered source.

Ingest is an **upsert** keyed by `(source, external_id)`: it maintains `first_seen_at`/`last_seen_at`/`is_active`/`content_hash` on `Job`, and a changed hash clears the embedding and marks existing matches `stale`. In front of it sits a fingerprint merge (normalised title + company + city): a new key matching another source's existing row by non-null `fingerprint` is recorded under that row's `raw["duplicates"]` and creates no row. Running ingest twice with the same data must be a no-op besides `last_seen_at`.

## Roadmap (stage-gated; each stage runs end to end)

0 Foundation → 1 Vertical slice without AI (Arbeitnow, SQLite, CLI, API) → 2 LangGraph matching + backfill → 3 Scheduler + inactive marking → 4 `Notifier` + first channel → 5 More sources (Himalayas, Remotive; LinkedIn and Indeed via JobSpy; Google Jobs dropped, Jooble deferred) → 6 Postgres/Docker (the Reflex UI and i18n were dropped on 2026-10-22; auth and multi-user on 2026-11-11) → ~~7 Quotas, BYOK, public demo~~ dropped (no hosted demo).

Follow this order unless the user says otherwise. TDD for all logic; tests never touch the network (fixtures + `respx`; LangChain fake models). Real-API tests live behind `pytest -m integration` and are off by default.

## Commands

- `uv sync --all-groups` — install (Python 3.12 is pinned in `.python-version`; never use the system Python).
- `uv run pytest` — unit tests, no network. Single test: `uv run pytest tests/sources/test_arbeitnow.py::test_fetch_maps_fields -v`.
- `uv run pytest -m integration` — opt-in tests against real APIs (off by default via `addopts`).
- `TEST_DATABASE_URL=postgresql+psycopg://... uv run pytest` — the suite on Postgres (CI job `test-postgres`); tests marked `sqlite_only` skip there.
- `docker compose up -d` — app + Postgres (needs `POSTGRES_PASSWORD` in `.env`). `bash scripts/compose_smoke.sh` smoke-tests the stack under its own project name (CI workflow `docker.yml`, which also pushes `ghcr.io/filippoturazzi/jobscout` from `main`).
- `uv run ruff check .` / `uv run ruff format .` — lint/format; both must be clean before committing.
- `uv run mypy src` — strict type check of `src/`; must be clean before committing (CI enforces it).
- `uv run jobscout fetch|jobs|searches|repair-descriptions|upgrade-db|serve` — CLI. `search`, `match`, `matches` and `jobs` take `--search ID` (default: the latest search); `upgrade-db` converts a pre-saved-searches database after backing it up. `serve` runs uvicorn on `jobscout.api.app:app`.
- API: `GET/POST /searches`, `POST /searches/from-resume` (multipart; `pipeline/resume_file.py` removes the contacts, `matching/resume.py` reads it once), `GET /searches/{id}/resume`, `GET/PATCH/DELETE /searches/{id}` (PATCH renames), `POST /searches/{id}/answers|refinements|reread|run|rank|stop` (answers also take the role, `choice: "role"`, typed from the summary's edit modal; stop: the run ends at its next term or job, keeping what it has; after the first search the page runs again on every refinement or edit), `GET /searches/{id}/export.xlsx` (the page's export) and `export.csv`, `GET /searches/{id}/runs/{run_id}`, `GET /searches/{id}/matches` (scored matches, plus `unscored`: the fetched jobs with no score, by stored similarity), `PATCH /matches/{id}`, `GET /my-jobs`, `GET /jobs`, `GET /status`, `PUT /me/locale` (these replaced `/preferences`, `/search` and `GET /matches`).
- `GET /runs` — run history (ingest, match, digest, search). The scheduler runs inside `serve` and is off by default (`SCHEDULER_ENABLED=true` turns it on); `POST /searches/{id}/run` runs regardless.
- `uv run jobscout match|matches` — run the matching graph / list scored matches (needs a provider key).
- `uv run jobscout search` — one search in the foreground: profile terms → every source → scoring, then the ranking (needs a provider key).
- `node --test tests/web/*.test.js` — the page's JS modules (Node's built-in runner, no packages).
- `uv run python scripts/seed_demo.py demo.db` — a demo database with searches in every state; serve it with `DATABASE_URL=sqlite:///demo.db uv run jobscout serve`.
- CI (`.github/workflows/ci.yml`) runs ruff check, ruff format --check, mypy, pytest and `node --test tests/web/*.test.js`, plus pytest on Postgres; `docker.yml` runs the compose smoke test and publishes the image.
