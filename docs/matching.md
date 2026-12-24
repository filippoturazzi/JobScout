# Matching, the scheduler and the e-mail digest

Every setting named here is documented in [`.env.example`](../.env.example).

## Matching

```bash
cp .env.example .env          # set LLM_API_KEY and GOOGLE_API_KEY
uv run jobscout match --dry-run   # ranked candidates, no LLM call (still embeds)
uv run jobscout match             # score them (bounded by MAX_LLM_EVALUATIONS_PER_RUN)
uv run jobscout matches --min-score 70
```

Two keys go in `.env`. `LLM_API_KEY` drives the chat model and can come from any supported
provider (Groq, DeepSeek, Google, OpenAI or Anthropic): JobScout recognises the provider from
the key's prefix and picks a cheap default model, so there is nothing else to set. Groq and
DeepSeek are the cheapest way to search every day; Gemini's free chat tier allows only about
20 requests a day. `GOOGLE_API_KEY` drives the embeddings (Gemini, free tier, bounded per
minute rather than per day), because most chat providers have no embeddings; a Google
`LLM_API_KEY` serves both. `.env.example` lists the prefixes, default models and prices, and
the optional `LLM_PROVIDER`, `LLM_MODEL` and `EMBEDDING_PROVIDER` overrides.

Each match carries a 0–100 score, a written justification, matched and missing skills, and
red flags. A cosine prefilter over cached embeddings decides what is worth an LLM call, so a
run costs a bounded number of requests. `--dry-run` makes no LLM call, but it still embeds
up to `MAX_EMBEDDINGS_PER_RUN` jobs (100 by default, sized to the Gemini free tier's
per-minute token budget) that have no cached vector yet, so it does spend
embedding quota. A real run ends with a summary line whose `pending=` counter is how many
candidates are still waiting for a vector — run `jobscout match` again to score the rest.
Without a provider key, everything except matching still works.

## Running continuously

The scheduler is **off by default**. Set `SCHEDULER_ENABLED=true` in `.env` and `jobscout
serve` runs it inside the API process, with these jobs: ingest (cheap HTTP) every
`INGEST_INTERVAL_MINUTES` (default 60) and matching (spends LLM and embedding quota) every
`MATCH_INTERVAL_MINUTES` (default 15), plus the digest below. The CLI always stays manual.
Scheduled ingest has no search terms, so it never reaches the scraped sources; only a search
does, and a search is always started by you (`POST /searches/{id}/run` runs even with the scheduler off). A failing
matching job backs off exponentially, capped by `MAX_BACKOFF_TICKS`; ingest does not back
off, since it is cheap keyless HTTP with no quota to protect. `GET /runs` lists what each run
did and whether it succeeded.

A change to a search's preferences scores nothing by itself: it marks the affected matches
stale. They are re-scored by the next run of that search, or by the scheduler's matching job on
its interval, search by search. With `SCHEDULER_ENABLED=false` they stay `stale` until you run
the search again or `jobscout match`. Scheduled ingest has no search terms, so what it collects
does not feed any search's scoring: a search scores only what it fetched itself, and a search is
run from the page (`POST /searches/{id}/run` in the API) or with `jobscout search`.

## E-mail digest

JobScout can e-mail you a daily digest of good matches. Set the `SMTP_*` settings and
`DIGEST_HOUR` in the environment (they are documented, commented out, in `.env.example`),
then set your address as the `notify_email` preference of a search; it is a user preference,
not operator config. No screen, route or command sets it yet, so for now it takes one statement
on the database:

```sql
UPDATE user_preferences SET notify_email = 'you@example.com' WHERE search_id = 1;
```

The digest is a scheduler job. It sends at most one message a day per user, at or after
`DIGEST_HOUR` in the server's local time, with at most 20 matches per message. That local
time is the process's timezone, so set `TZ` (for example `TZ=America/Sao_Paulo`) wherever the
default is not what you want — a container usually runs on UTC, which would silently turn
`DIGEST_HOUR=9` into 06:00 in UTC-3. Nothing is sent when no match clears your
`min_score_to_notify`; dismissed matches and inactive jobs are skipped. Each match is
announced once: it is stamped with `notified_at`, so re-scoring it later does not announce
it again. If a send fails, nothing is marked and the next firing retries.
`GET /runs?job=digest` shows what each digest run did.

E-mail needs both `SMTP_HOST` and `SMTP_FROM`; if either is unset it is disabled, silently
(no `Run` row, only an INFO log line), and everything else keeps working. The digest runs only
inside the scheduler, so it never fires from the CLI alone or with `SCHEDULER_ENABLED=false`.
