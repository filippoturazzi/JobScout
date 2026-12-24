# A search from a résumé

Date: 2026-12-24. Amends `2026-11-07-chat-interface-design.md` and closes the last open item of
`design/JOBSCOUT_UI_SPEC.md` (§3.2, the paperclip).

## 1. Intent

Starting a search means writing a paragraph about yourself. People write little ("junior python
job, remote or hybrid in SP"), so the scoring reports Git or Docker as missing for someone who
knows both. The user wants to drop a résumé in place of the text: less typing, fairer scores.

## 2. Goals, non-goals, anti-goals

**Goals**
- Start a search from a résumé file alone, or from a file plus a line of text.
- Accept the formats people have: PDF, `.docx`, `.odt`, `.rtf`, `.txt`, `.md`.
- Julius asks which job the person wants, suggesting roles from the résumé.
- Contact details are removed on this machine before anything reaches a provider.

**Non-goals (now)**
- Scanned résumés (OCR) and the old binary `.doc`. Both get a message saying what to do.
- One résumé shared by every search: it belongs to one search.
- Attaching or replacing a résumé in a search that exists. A new search does it.
- Writing or improving résumés.

**Anti-goals**
- Assuming the next job is the last one. Someone leaving support for data must not get support jobs.
- Sending the file itself, or contact details we could recognise, to a provider.
- Claiming that anonymisation is complete.

## 3. Decided with the user

- One résumé per search, in place of the paragraph; several formats.
- Contact details removed before sending; the text is kept, the file is not.
- With only a résumé, Julius asks the role and offers three or four suggestions plus free typing.
- The résumé is part of the conversation (approach 1 below).

## 4. Approaches

1. **The résumé is part of the conversation (picked).** Drop the file and click. Costs a new question
   and changes in the conversation, the reading and the page.
2. **The résumé fills the text field.** Far simpler and transparent, but the person must read and edit
   a text again, which is what they wanted to avoid.
3. **Send the file to the model.** Reads scans too, but contact details would leave the machine and not
   every supported model reads files. Ruled out.

## 5. The rule that shapes it

**A résumé says what someone has done; only the person says what they want.** So the résumé gives the
professional summary, the skills and the role suggestions. Role, level, work mode and place come only
from what the person types or answers. A résumé alone therefore leads to these questions: role, level,
work mode, place. Skills are not asked; they appear in the summary, editable as today. Anything typed
with the file ("junior data analyst, remote, Brazil") skips its question, as it does today.

## 6. Flow

```
[ 📎 cv.pdf  ✕ ]
[ Anything to add? e.g. "remote, junior"                      📎  ↑ ]
  Contact details are removed before the AI reads it. Check for names and addresses.

You:     📄 cv.pdf                          (click: the text that was sent)
Julius:  I read your résumé. Which job are you looking for?
         ( Data Analyst ) ( Python Developer ) ( BI Analyst )   [ another role… ]
Julius:  level → work mode → place → the usual summary → search
```

1. The file is chosen with the paperclip or dropped on the composer (home page only). Send works with a
   file and no text.
2. The server extracts the text, cleans it, and saves the search.
3. The model reads the cleaned résumé once: summary, skills, roles. If the person typed something, the
   existing `read_profile` reads that text, a second call. Refinements later reread only typed text;
   the résumé is never sent again after a successful reading.
4. On failure the search keeps the cleaned text, and the existing "Try again" repeats the reading.

## 7. Parts

### 7.1 `pipeline/resume_file.py`: bytes to clean text (pure; no network, no database)
- `extract_text(data, filename) -> str`. The format is recognised by content: `%PDF`, `{\rtf`, a zip
  with `word/document.xml` or ODF's `content.xml`, the OLE signature for `.doc`. Only `.txt` and `.md`
  go by extension (UTF-8, then cp1252).
- PDF through `pypdf` and RTF through `striprtf`, both BSD and pure Python. `.docx` and `.odt` are zips
  of XML, read with the standard library, tables and text boxes included.
- Limits: 5 MB upload, 20 MB for any XML after unzipping, 20,000 characters kept.
- `ResumeError(code)`: `unsupported`, `old_doc`, `too_large`, `protected`, `unreadable`, `no_text` (under
  200 characters, which is what a scan gives).
- `remove_contacts(text) -> str`, by pattern: e-mails, phones, CPF, labelled RG and dates of birth, CEP,
  links, and lines that are a street address or start with a label such as "Endereço" or "Address". The
  name is taken from the first line when it looks like one (two to five capitalised words, no digit, not
  a role or a section heading) and removed everywhere. In a two-column page it comes later: a line that looks
  like a name also counts when the e-mail, the profile link or the file name spells part of it. Year ranges ("2019–2023") must survive.

### 7.2 `matching/resume.py`: the reading
- `read_resume(text, chat, locale) -> ResumeReading`, structured output:
  - `summary`: 100–180 words on experience, projects, education, languages and years, in the page's
    language. Never a name, a contact or an employer's address.
  - `skills`: up to 12 that the résumé shows, most relevant first.
  - `roles`: up to 4, each `{name, terms}`; the name has at most 3 words, and `terms` holds 1–4 other
    titles for the same role, never a skill alone. They cover the closest next steps, not only the last job title.
- `remove_contacts` runs over the summary too, in case the model repeats something.

### 7.3 `pipeline/conversation.py`
- `Conversation.resume: Resume | None = None`, with `filename`, `text`, `summary`, `skills`, `roles`.
  Conversations are stored as JSON, so **no schema change and no upgrade step**. Old rows load as before.
- `paragraph` may be empty when there is a résumé. The `reading` then is an empty `ExtractedProfile`.
- `_terms`: a role answer that names a suggested role uses that role's terms, its name first; a typed one
  uses what was typed, as the summary's edit does today.
- `_skills`: the answer, else the typed text's skills, else the résumé's. With résumé skills the skills
  question is not pending.
- `role` becomes a transcript question (listed in `asked`) when there is a résumé, with the suggestions as
  options. Without one it behaves as today.
- `to_preferences`: `profile_summary` is the résumé's summary, then the typed text and refinements. It is
  what the embedding and each evaluation see, never the full résumé.
- `title`: until a role is known, the file's name without its extension.

### 7.4 API
- `POST /searches/from-resume`, multipart: `file`, and `text` (optional). Answers `SearchRead`, 201.
  Needs `python-multipart`. `POST /searches` does not change.
- `SearchRead.resume`: `{filename, roles}`. `GET /searches/{id}/resume` gives the cleaned text.
- A `ResumeError` answers 422 with `code: "resume_<code>"`. Nothing is saved.
- The file's name and content are never logged.

### 7.5 Page
- `composer.js`: an optional attachment (paperclip, drop, chip with remove), used by the home page only.
  With a file, empty text can be sent.
- The transcript's first bubble shows the file, and the text below it if any. Clicking the file opens the
  text that was sent, in the existing dialog style.
- The role question shows the suggestions as chips plus the text field, like the city question.
- Each error code has its own sentence, in English and pt-BR. `no_text`: "I couldn't read any text. If it
  is a scan, export the résumé as PDF from Word or Google Docs."
- Tokens and components from `DESIGN.md`; both themes; the paperclip works by keyboard.

## 8. Privacy, stated plainly
- Patterns catch e-mails, phones, documents and links well; names and addresses only most of the time. The
  page says so next to the file, and the sent text can be read.
- The database keeps the cleaned text and the file's name, on the operator's machine. Deleting the search
  deletes both.
- `SECURITY.md` gains a line on this.

## 9. Testing (TDD, no network)
- Extraction: one small invented résumé in each format, plus an encrypted PDF, an image-only PDF, a `.doc`,
  a renamed file, an oversized upload and a zip that expands past the limit.
- Contacts: a table of Brazilian and international forms, and what must survive (year ranges, "Python
  3.12", "C++", salaries).
- Conversation: résumé alone, résumé plus text, suggested and typed role, refinement, old stored rows.
- API and page: success, each error, retry after a failed reading, sending with no text.
- One opt-in integration test with a real model. Before merging, a live run with an invented résumé whose
  owner is changing careers.

## 10. Builder's calls (correct any of them)
- Level is asked even though a résumé hints at it, because a career change resets it.
- Links go too, GitHub and portfolio included: they identify the person and the model cannot open them.
- The summary is in the page's language, matching the scoring texts.
- No CLI command for it.

## 11. Order
1. Extraction and contact removal. 2. The reading. 3. Conversation and preferences. 4. API. 5. Page.
6. Docs, changelog and the live run.
