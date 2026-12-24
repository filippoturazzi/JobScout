# Contributing

Bug reports, job sources, translations and fixes are welcome. Issues can be in English or
Portuguese; code, comments and commit messages are in English.

For anything larger than a fix, open an issue first so we can agree on the approach.

## Set up

You need [uv](https://docs.astral.sh/uv/) and, for the page's tests, Node 22.

```bash
uv sync --all-groups
uv run pytest
```

No API key is needed: the tests never touch the network. To see the page with data, use the
[demo database](README.md#try-it-without-a-key).

## Before opening a pull request

CI runs these, so run them first:

```bash
uv run ruff check . && uv run ruff format --check .
uv run mypy src
uv run pytest
node --test tests/web/*.test.js
```

Write the test before the code when you can, and keep one subject per pull request.

## Add a job source

1. Implement `JobSource` (`src/jobscout/sources/base.py`) in `src/jobscout/sources/<name>.py`. It
   does HTTP and returns `RawJob`s; it never touches the database. `remotive.py` is a short example.
2. Register it in `sources/registry.py`. If it needs a key, add it to `SOURCE_MISSING_CREDENTIALS`,
   so that it stays off without one.
3. Save a real API response in `tests/fixtures/` and add its line to `tests/sources/test_contract.py`.
   Remove personal data such as e-mails and phone numbers from it.
4. Add `source_<name>` to both files in `src/jobscout/web/locales/`.

Two rules:

- **A fresh clone must work without registering anywhere.** A source that needs a key is optional.
- **No scrapers in this repository.** Use documented APIs. LinkedIn and Indeed go through JobSpy.

Return everything you fetched, even what does not match the query: filtering happens in
`pipeline/filters.py`.

## Where things live

Dependencies point only downward:

| Package | Does |
|---|---|
| `api`, `cli`, `scheduler` | Thin shells over `pipeline` |
| `pipeline` | Composes everything: ingest, filters, matching, searches |
| `sources` | Job boards to `RawJob`; no database |
| `matching` | Embeddings, LLM and the LangGraph graph; no HTTP of its own |
| `notifiers` | E-mail |
| `web` | The page: plain HTML, CSS and ES modules. Read `web/design/DESIGN.md` first |

Settings of whoever runs the app live in the environment (`config.py`). What a user wants from a
search lives in the database. The two never mix.

Design decisions are in `docs/superpowers/specs/`, and `CLAUDE.md` holds the guidance for coding agents.
