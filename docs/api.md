# HTTP API

`uv run jobscout serve` publishes interactive docs at <http://127.0.0.1:8000/docs>. There is no
login: see [self-hosting](self-hosting.md) before exposing it.

| Method | Path | Description |
|--------|------|-------------|
| GET    | `/health` | Liveness |
| GET    | `/status` | LLM key found (never the key), provider, models, sources, the running search, your locale |
| PUT    | `/me/locale` | `{"locale": "en" \| "pt-BR"}` |
| GET    | `/searches` | Your searches, most recently used first |
| POST   | `/searches` | `{"paragraph": ...}`: a new search, read once; the answer carries the first question |
| POST   | `/searches/from-resume` | Multipart `file` (PDF, `.docx`, `.odt`, `.rtf`, `.txt`, `.md`, up to 5 MB) and optional `text`: a new search from a résumé. A file it cannot use is a 422 with `code: "resume_..."` |
| GET    | `/searches/{id}/resume` | The résumé's text as the model received it, without contact details |
| GET    | `/searches/{id}` | The search and its conversation |
| PATCH  | `/searches/{id}` | `{"title": ...}`: rename it; your title is kept through later changes |
| DELETE | `/searches/{id}` | Remove it with its matches; the jobs stay |
| POST   | `/searches/{id}/answers` | Answer one of its questions |
| POST   | `/searches/{id}/refinements` | `{"text": ...}`: add to the paragraph and read it again; never runs the search |
| POST   | `/searches/{id}/reread` | Try the reading again after it failed |
| POST   | `/searches/{id}/run` | Confirm the conversation, then fetch and score in the background; returns `{"run_id": ...}`; refused while another search runs |
| POST   | `/searches/{id}/rank` | Score what the search already holds, calling no source |
| POST   | `/searches/{id}/stop` | Stop its run at the next term or job, keeping what came in; `{"stopping": false}` when nothing of it runs |
| GET    | `/searches/{id}/export.xlsx` | Its scored jobs as a formatted Excel workbook, in your language |
| GET    | `/searches/{id}/export.csv` | The same jobs as plain CSV, for scripts (commas, UTF-8 with a BOM) |
| GET    | `/searches/{id}/runs/{run_id}` | That run's progress: its counters are written while it runs |
| GET    | `/searches/{id}/matches` | Scored matches, best first (`?min_score=`, `?status=`, `?limit=`); dismissed and applied ones only with `?status=` |
| PATCH  | `/matches/{id}` | `{"status": "saved" \| "dismissed" \| "applied"}`; dismissed and applied are never re-scored |
| GET    | `/my-jobs` | Jobs you saved or applied for, across searches |
| GET    | `/jobs` | Active jobs passing a search's preferences (`?search_id=`, default the latest; `?all=true` ignores them; `?limit=`) |
| GET    | `/sources` | Every enabled source, and for a dormant one what would wake it |
| GET    | `/runs` | Run history (ingest, match, digest, search), newest first |

## A search from the terminal

```bash
curl -X POST http://127.0.0.1:8000/searches -H "Content-Type: application/json" -d '{"paragraph": "<a paragraph about you>"}'
curl -X POST http://127.0.0.1:8000/searches/1/run      # after answering its questions
uv run jobscout search             # the same run in the foreground, on the latest search
```
