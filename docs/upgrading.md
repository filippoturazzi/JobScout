# Upgrading an existing database

A fresh database needs none of this: it is only for installs made before November 2026. Do the
steps in order.

Stage 4 adds columns to tables that already exist, and `create_all` only creates missing
tables, so an install created before stage 4 fails with "no such column" until you run these
statements once:

```sql
ALTER TABLE "match" ADD COLUMN notified_at DATETIME;
CREATE INDEX ix_match_notified_at ON "match" (notified_at);
ALTER TABLE user_preferences ADD COLUMN notify_email VARCHAR;
```

The index is not optional: every digest selection filters on `notified_at`, so skipping the
`CREATE INDEX` leaves the install correct but progressively slower. A fresh database needs
none of this.

The profile search (stage 5) adds three columns: the search terms extracted from your profile
paragraph, the hash that decides when to extract them again, and the user a search run
belongs to. Without them `jobscout serve` stops at startup with `no such column:
user_preferences.search_terms`:

```sql
ALTER TABLE user_preferences ADD COLUMN search_terms JSON NOT NULL DEFAULT '[]';
ALTER TABLE user_preferences ADD COLUMN profile_hash VARCHAR;
ALTER TABLE run ADD COLUMN user_id INTEGER;
CREATE INDEX ix_run_user_id ON run (user_id);
```

Empty terms and no hash just mean the next search extracts them from the paragraph.

The scraped sources add one more column, `fingerprint` (normalised title + company + city),
which is how one vacancy arriving from several sources becomes one row:

```sql
ALTER TABLE job ADD COLUMN fingerprint VARCHAR;
CREATE INDEX ix_job_fingerprint ON job (fingerprint);
```

The index is not optional here either: every new posting is looked up by `fingerprint`, so
skipping the `CREATE INDEX` makes each ingest scan the whole `job` table. There is nothing to
back-fill by hand, and no SQL could do it, since the normalisation runs in Python: existing
rows start with a NULL fingerprint, which never merges with anything, and each one gets its
fingerprint the next time its source lists it again. From then on it can absorb another
source's copy of the same vacancy. A row whose source no longer lists it keeps a NULL
fingerprint forever and never merges. Only a different source merges: a repost from the
same source under a new id stays its own row. A posting with no company has no fingerprint and
never merges, since its title alone would collapse different vacancies.

What the merge is for, honestly: it was built for Google Jobs, which aggregates LinkedIn and
Indeed, so one vacancy would have arrived three times. Google was dropped (no capture returned
postings). Between LinkedIn and Indeed it fires only when title, company and city agree
exactly, and their formats rarely do: LinkedIn writes `Greater São Paulo Area` where Indeed
writes `São Paulo, SP, Brazil`, and LinkedIn titles carry suffixes Indeed's do not. The key is
kept strict on purpose, because a loose one would silently delete real vacancies; the column is
infrastructure for the next aggregating source more than a feature today.

Ruling a country out (how "abroad" is stored: `regions` empty, the home country in
`excluded_regions`) adds one more column:

```sql
ALTER TABLE user_preferences ADD COLUMN excluded_regions JSON NOT NULL DEFAULT '[]';
```

## Saved searches (2026-11-07)

This version reorganises preferences into saved searches: your preferences become your first
search, and matches belong to a search instead of directly to you. The `ALTER TABLE` lines
above do not cover this, and every command stops with a message until the database is
converted. Run, once:

```bash
uv run jobscout upgrade-db
```

It copies the SQLite file to `<file>.bak-YYYYMMDD-HHMMSS` first, then converts it in one
transaction, keeping every match with its id and status (applied and dismissed included); if
anything fails, nothing changes. It never overwrites an earlier backup. Postgres is not supported
by the upgrade, which refuses it (no released install uses it).
Stored `titles` become the first search terms, and the next "Search jobs" saves them as terms only
(`titles` empty), since the conversation owns the preferences now.
The same command also adds the `run.sources` column (per-source progress of a search run) to a database that already has saved searches.
