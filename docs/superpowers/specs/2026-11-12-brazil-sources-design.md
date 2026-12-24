# Brazilian sources: GitHub job repos and Jooble

**Date:** 2026-11-12 · **Status:** approved in chat, 2026-11-12 · **Branch:** `feat/brazil-sources`

Supersedes Jooble's deferral in `2026-10-23-scraped-sources-and-linkedin-design.md` §4 and
Task 7 of `docs/superpowers/plans/2026-10-23-scraped-sources-and-linkedin.md`.

## 1. Why

The user needs more postings in Brazil, above all on-site and hybrid ones. Today only two
sources carry them, LinkedIn and Indeed (`indeed.com.br`). Both go through JobSpy, which is
the most fragile path. Himalayas and Remotive are remote-only. A local database check on
2026-11-12 found 78 Brazilian postings from LinkedIn, 86 from Indeed, 9 from Himalayas and
none from Remotive.

**User's rule:** a fresh clone must never *require* an API key. The user will not ship a key
of their own, because clones would burn through its quota. A source that needs a key is
acceptable only if it is optional: without the key it stays off, and everything else works.

## 2. Goals, non-goals, anti-goals

**Goals**
- A keyless `github` source reading Brazilian tech job repos, on by default.
- An optional `jooble` source: in the default `SOURCES`, off until `JOOBLE_API_KEY` is set,
  with the status screen saying why.
- Each one is one file in `sources/`, a captured fixture and a contract-test entry (the
  `CLAUDE.md` rule).

**Non-goals**
- Gupy, Catho, Vagas.com, InfoJobs, Programathor: these have no documented public API.
- Fetching Jooble's full posting text (see §4.4).
- Any UI work beyond the two source-description strings in the locales.

**Anti-goals**
- Forging a browser User-Agent, or any scraping outside JobSpy.
- A source that a clone cannot run without registering somewhere.
- Hand-written fixtures. Both fixtures are captured from the live API.

## 3. Source `github`

### 3.1 What it reads
These are open issues on community job repos, where each issue is one posting. Only two repos
were active on 2026-11-12:

| Repo | Open issues | Newest |
|---|---|---|
| `backend-br/vagas` | 41 | 2026-11-09 |
| `frontendbr/vagas` | 8 | 2026-10-19 |

`react-brasil/vagas`, `androiddevbr/vagas`, `qa-brasil/vagas` and `datascience-br/vagas`
have been idle since 2023 or earlier and are left out. Roughly a third of the open issues
are on-site or hybrid in Brazil (São Paulo, Belo Horizonte, Curitiba, Joinville).

### 3.2 API
`GET https://api.github.com/repos/{owner}/{repo}/issues?state=open&per_page=100&page=N`,
a documented REST endpoint. Without a token the limit is 60 requests per hour per IP, and one
run needs about 2 requests per repo.

**Settings (operator config, env):**
- `GITHUB_JOB_REPOS`: comma-separated `owner/repo`, default `backend-br/vagas,frontendbr/vagas`.
  *Builder's call:* all listed repos are assumed to be Brazilian communities (see §3.4).
- `GITHUB_TOKEN`: optional, only raises the rate limit; sent as `Authorization: Bearer`.
  **Never required.** `github` is absent from `SOURCE_MISSING_CREDENTIALS`.

### 3.3 Shape
- `supports_search = False`: it is a catalogue, fetched once per search (`_queries_for`
  already does this). Scheduled ingest reaches it too, which keeps `last_seen_at` fresh.
- `all_remote = False`, `searches_by_location = False`, `term_budget = None`.
- It follows `Link: rel="next"` pagination, with a hard page cap per repo (*builder's call*,
  e.g. 5) so a large repo cannot eat the hourly limit.
- A rate-limited response (403/429 with `x-ratelimit-remaining: 0`) raises, so the run marks
  the source failed with a readable message. It does not return an empty list.

### 3.4 Mapping to `RawJob`
- **Skip:** items with a `pull_request` key, and repo-rules issues: no labels **and**
  `author_association` in `OWNER`/`MEMBER`/`COLLABORATOR`. On 2026-11-12 this matched exactly
  the three rules issues (`[EN-US] - Rules...` and `[PT-BR] - Regras...` by a `MEMBER`, and
  `ATENÇÃO: Leia nossas regras` by a `COLLABORATOR`). It keeps unlabelled postings opened
  by outsiders (`NONE`). A leading `[...]` is not a usable test, since the rules issues have
  one too.
- `external_id`: `"{owner}/{repo}#{number}"`. `url`: `html_url`. `posted_at`: `created_at`.
- `title`: the issue title with the leading `[...]` block removed. The full original title
  stays in `raw`.
- `location`: the text inside the leading `[...]` block, e.g. `Híbrido / São Paulo, Brasil`,
  `Joinville/SC`, `Remoto`. `pipeline.filters` already reads "híbrido"/"presencial" from the
  title and location (`_stated_on_premises_mode`), so the work mode survives in the text.
- `remote`: true when a label is `Remoto`/`Remote`, or the bracket says remote and names no
  on-site or hybrid word. `[São Paulo ou Remoto, Brasil]` counts as remote.
- `company`: the repos have no company field. *Builder's call:* use the text after the last
  ` - ` or inside the trailing `(...)` of the title when present (e.g. `DB1`, `Strider`),
  else `""`, as Remotive does.
- `description`: the issue body (Markdown) as plain text.
- `tags`: label names, minus housekeeping labels (`verificada`, `formato-sugerido`, `Stale`).
- **Region vouching:** when the location names no country (`Joinville/SC`), set
  `raw["searched_region"] = "Brazil"`, the same record JobSpy sources set, so
  `pipeline.filters` accepts it for a user whose regions include Brazil. A location that names
  another country (`Cidade do México, México`) gets no record and is filtered as usual.

### 3.5 Changed while building (2026-12-24)
- One rules issue (`frontendbr/vagas#7263`) carries a notices label, so housekeeping labels do
  not count as labels in the skip rule.
- `company` is read first after a final `na`/`no`/`at`, now the most common form. Trailing
  parentheses count only when they hold one word that is not a label, since they often list
  the stack (`(Node.js + React)`).
- A bracket that says hybrid or on-site outranks a `Remoto` label, and a work mode found only
  in the labels is added to `location`, where the filters read it.
- `jooble` (§4) is not built yet: `SOURCES` gained only `github`.

## 4. Source `jooble`

### 4.1 Verified behaviour (live, 2026-11-12)
- `POST https://br.jooble.org/api/{key}` with JSON `{"keywords": "...", "location": "..."}`
  returns `200 application/json`: `{"totalCount": int, "jobs": [...]}`. A search for
  "python" in "Brasil" gave 3,791; "python" in "São Paulo" gave 1,501 total, 30 per page.
- **The key is scoped to the country it was registered in.** The same key gives 403 on
  `jooble.org` (HTML), `us.jooble.org` (JSON `Access denied`), `pt.` and `de.`. The October
  403 was the host, not the key.
- Job fields: `id` (int), `title`, `location` (`"São Paulo, SP"`), `snippet` (HTML, about
  200 chars), `salary` (free text, often empty), `source`, `type` (`Efetivo`,
  `Temporário`...), `link`, `company`, `updated` (ISO datetime).

### 4.2 Settings
- `JOOBLE_API_KEY`: optional. `SOURCE_MISSING_CREDENTIALS["jooble"]` names it, so without
  it the source is skipped and `/status` and `/sources` show `missing JOOBLE_API_KEY`.
- `JOOBLE_COUNTRY`: default `br`. It picks the host `{country}.jooble.org`, and must be the
  country the key was registered in.
- `SOURCES` default becomes `himalayas,remotive,linkedin,indeed,github,jooble`.

### 4.3 Shape
- `supports_search = True`, `searches_by_location = True`, `all_remote = False`,
  `term_budget = None` (the shared default).
- One request per query: `keywords` = the term, `location` = `query.city` when set, else
  omitted (the host already scopes the country).
- A query whose location is a country other than `JOOBLE_COUNTRY` is not sent and returns
  `[]`, because the key cannot reach it. Not sending a query is not dropping fetched results.
- One page per term (*builder's call*). No pagination at first; it can come later if volume
  matters.
- Every job gets `raw["searched_region"]` = the English name of `JOOBLE_COUNTRY`'s country.
  The locations (`"São Paulo, SP"`) name no country.
- Mapping: `external_id` = `str(id)` (a missing id raises, as in Remotive); `description` =
  `html_to_text(snippet)`; `url` = `link`; `posted_at` = `updated`; `remote` = false, with
  the work mode read from the text by the filters; `salary` and `type` stay in `raw`.
- 403 raises with a message telling the operator the key does not match `JOOBLE_COUNTRY`.

### 4.4 Known limitation
Jooble returns only a snippet, never the full posting. Embedding and LLM scoring will see much
less text for these jobs. Fetching the `link` page would be scraping, which this repo forbids.
The user accepted this on 2026-11-12.

## 5. Everything else
- `.env.example`: the three new variables, commented, saying that none are required.
- README "Job sources" table: two rows; the default `SOURCES` line.
- Locales (`en.json`, `pt-BR.json`): `source_github` ("Brazilian tech job repos on GitHub" /
  "Repositórios de vagas tech do Brasil no GitHub") and `source_jooble` ("Searched by term,
  needs a free key" / "Busca por termo, precisa de chave grátis").
- `CLAUDE.md`: the current-state line and the roadmap no longer say Jooble is deferred, and
  `SOURCES` gets its new default.
- Tests never touch the network: `respx` against the two captured fixtures
  (`github_issues.json`, `jooble_search.json`), plus contract-test entries. Live tests sit
  behind `-m integration`, and the Jooble one skips without a key.
- The contract test's `HttpFixture` mocks only `GET`. It gains a method field, default
  `GET`, so Jooble's `POST` can be served. It builds sources with `Settings(_env_file=None)`,
  so the Jooble factory must construct without a key (as `build_sources` skips it anyway);
  the contract entry gives it a dummy key. The fixture's captured key never appears in
  the fixture or the mocked URL.
- `jobscout.db` and the user's `.env` are not touched; the fixture capture reads
  `JOOBLE_API_KEY` from the environment and strips nothing but the key from what it saves.
