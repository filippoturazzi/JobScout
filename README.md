# JobScout

**English** · [Português](README.pt-BR.md) · [Español](README.es.md)

[![CI](https://github.com/filippoturazzi/JobScout/actions/workflows/ci.yml/badge.svg)](https://github.com/filippoturazzi/JobScout/actions/workflows/ci.yml)
[![Docker](https://github.com/filippoturazzi/JobScout/actions/workflows/docker.yml/badge.svg)](https://github.com/filippoturazzi/JobScout/actions/workflows/docker.yml)
![Python 3.12](https://img.shields.io/badge/python-3.12-3776AB)
[![MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

Describe the job you want in a paragraph. JobScout searches several job boards for it, scores
every posting against your profile with an LLM, and tells you **why** each one fits or does not.
It runs on your machine, with your own key.

![A job's fit score with its explanation, matched and missing skills](docs/images/detail.png)

## What it does

- **Reads a paragraph, asks the rest.** Level, work mode, location and skills come from your own
  words; short questions settle what is missing.
- **Or starts from your résumé.** Attach a PDF, Word, ODT, RTF or text file and pick the job you want.
  Contact details are removed on your machine before the AI reads it, and the file is not kept.
- **Searches five sources**: Himalayas, Remotive, LinkedIn, Indeed and Brazilian job repos on GitHub.
- **Explains every score**: a 0–100 fit, the reasoning, matched and missing skills, red flags.
- **Keeps the LLM bill small.** Embeddings discard weak candidates before any LLM call, and each
  run has a hard cap.
- **Works with the model you have**: Groq, DeepSeek, Google, OpenAI, Anthropic or a local Ollama.
- **Keeps track**: save, apply, dismiss, refine a search, export it to Excel.
- **English and Portuguese** interface, dark and light.

| Describe | Compare |
|---|---|
| ![Home page](docs/images/home.png) | ![Ranked results](docs/images/results.png) |

## Quick start

You need [uv](https://docs.astral.sh/uv/getting-started/installation/) (it installs Python itself)
and one or two free API keys.

```bash
git clone https://github.com/filippoturazzi/JobScout.git && cd JobScout
uv sync
cp .env.example .env
uv run jobscout serve
```

Before the last command, fill in two keys in `.env`:

| Key | For | Where |
|---|---|---|
| `LLM_API_KEY` | Reading your profile and scoring jobs | Any supported provider; [Groq](https://console.groq.com/keys) has a free tier |
| `GOOGLE_API_KEY` | Embeddings | [Google AI Studio](https://aistudio.google.com/apikey), free |

A Google key in `LLM_API_KEY` serves both. Then open <http://127.0.0.1:8000>.

> [!IMPORTANT]
> LinkedIn and Indeed have no public API, so JobScout scrapes them through
> [JobSpy](https://github.com/speedyapply/JobSpy), from your own IP address and against those
> sites' terms of use. To leave them out, set `SOURCES=himalayas,remotive,github` in `.env`.
> [More about the sources](docs/sources.md).

### Try it without a key

A demo database with made-up jobs:

```bash
uv run python scripts/seed_demo.py demo.db
DATABASE_URL=sqlite:///demo.db uv run jobscout serve              # bash
$env:DATABASE_URL = "sqlite:///demo.db"; uv run jobscout serve    # PowerShell
```

### Run it 24 hours a day

`docker compose up -d` starts the app, the scheduler and Postgres. [Self-hosting](docs/self-hosting.md)
covers the server setup and how to open it from your phone.

## How it works

```mermaid
flowchart LR
    P["Your paragraph"] --> T["Search terms"] --> S["5 job sources"] --> D["Merge, filter and store"]
    subgraph LangGraph["Matching graph, one job at a time"]
        E[embed] --> F{"similar enough?"}
        F -->|"yes"| L["LLM: score and reasons"]
        F -->|"no"| X["Low fit, no LLM call"]
    end
    D --> E
```

Collecting, merging duplicates and filtering are plain Python. LangGraph runs only the matching
graph, whose conditional edge is what keeps weak candidates away from the LLM.

Built with FastAPI, LangGraph, LangChain, SQLModel (SQLite or Postgres), APScheduler and a page in
plain HTML, CSS and JavaScript with no build step.

## Documentation

- [Job sources](docs/sources.md): what each one needs, and what to do when one is blocked
- [Matching, scheduler and e-mail digest](docs/matching.md)
- [Self-hosting with Docker](docs/self-hosting.md)
- [HTTP API](docs/api.md)
- [Upgrading an old database](docs/upgrading.md)
- Every setting: [`.env.example`](.env.example)

There is no login. JobScout listens on `127.0.0.1` only; read [self-hosting](docs/self-hosting.md)
before exposing it.

## Contributing

A new job board is one file and one test. See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[MIT](LICENSE)
