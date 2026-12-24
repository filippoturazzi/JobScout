# Changelog

Versions follow [Semantic Versioning](https://semver.org).

## Unreleased

- A search shows only jobs within one level of yours: a junior sees internships, junior and mid jobs, never
  senior ones. The level comes from the title or, when it states none, from the board. "Sênior" with an
  accent used to slip through. Existing results are filtered too.
- A search can start from a résumé (PDF, `.docx`, `.odt`, `.rtf`, `.txt`, `.md`) instead of a paragraph.
  Contact details are removed before the model reads it, and Julius asks which job it is for.
- The page exports a formatted Excel workbook instead of a CSV, in the page's language. The CSV is still
  available in the API.
- A job whose board sends no logo shows the icon of the company's site, when the posting names it.
- Skills and warnings are written in the page's language, like the reasoning. Jobs scored before keep
  their text.
- A search's title no longer repeats the level ("Junior Python Junior").

## 0.1.0 - 2026-12-24

First release.

- Searches from a paragraph, with short questions for what it leaves open, saved and refined over time.
- Five sources: Himalayas, Remotive, LinkedIn and Indeed (through JobSpy), and Brazilian job repos on
  GitHub.
- Scores from 0 to 100 with the reasoning, matched and missing skills and red flags, using Groq,
  DeepSeek, Google, OpenAI, Anthropic or Ollama.
- A page in English and Brazilian Portuguese, in dark and light, plus an HTTP API and a CLI.
- SQLite by default; Docker Compose with Postgres and the scheduler for a server.

Known limits: the address of the e-mail digest can only be set in the database, and there is no
schema migration tool yet.
