# Security

## Reporting a vulnerability

Please do not describe a vulnerability in a public issue. Use **Report a vulnerability** in the
repository's [Security tab](https://github.com/filippoturazzi/JobScout/security). If the button is not
there, open an issue asking for a private contact, without any detail.

Fixes go to the latest release only.

## What to know when running it

- **There is no login.** Whoever reaches the page can run searches and spend your LLM key. JobScout
  listens on `127.0.0.1`, and Docker publishes it there too. To reach it from elsewhere, use one of the
  ways in [self-hosting](docs/self-hosting.md).
- **Your keys stay in `.env`**, which Git ignores. The API never returns them.
- **Your profile text goes to the providers you configure**, for the LLM and the embeddings. Search
  terms go to the job boards.
- **A résumé is cleaned before it is sent.** E-mails, phones, documents and links are removed on your
  machine by pattern; names and addresses only when they are recognised, so one may slip through. Click the
  file in the conversation to read what was sent. The database keeps that text and the file's name, never
  the file; deleting the search deletes both.
- **Your browser loads company logos** from the job boards' servers. When a posting has none but names
  the company's site, it asks Google's icon service for that site's icon. The page's fonts come from
  Google Fonts.
