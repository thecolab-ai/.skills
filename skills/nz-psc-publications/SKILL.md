---
name: nz-psc-publications
description: "Search documents published by New Zealand's Public Service Commission: Cabinet papers and minutes, briefings and advice to the Minister for the Public Service, official information (OIA) responses, inquiry reports, guidance and model standards, chief executive pay and expense disclosures. Use for \"what Cabinet papers has the Public Service Commission released\", \"OIA responses about public service job cuts\", \"latest briefing to the Public Service Minister\" or \"code of conduct guidance for public servants\". Gives titles, dates, types and links. Not other agencies' documents, OIA performance statistics, FYI requests, laws, or the contents of the PDFs."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "government"
  thecolab.source_owner: "Public Service Commission Te Kawa Mataaho"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.publicservice.govt.nz/publications"
  thecolab.allowed_domains: "www.publicservice.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ Public Service Commission publications

Search the 3,200 or so documents on the Public Service Commission's publications page: Cabinet papers, ministerial advice,
official information responses, inquiries, guidance and disclosures.

## Commands

```bash
python3 skills/nz-psc-publications/scripts/cli.py search workforce --type oia --from 2026-10-01 --json
python3 skills/nz-psc-publications/scripts/cli.py search --type "cabinet paper" --limit 10
python3 skills/nz-psc-publications/scripts/cli.py search job cuts --json
python3 skills/nz-psc-publications/scripts/cli.py search redundancies redundancy restructure --any
python3 skills/nz-psc-publications/scripts/cli.py search --topic pay --offset 25 --json
python3 skills/nz-psc-publications/scripts/cli.py filters
```

- `search [WORDS]` lists matching documents, newest first, with title, date, types, topics, file size and link. With no
  words it lists the latest.
- All words must match. `--any` matches any of them. Put a phrase in double quotes inside single quotes: `'"job cuts"'`.
- `--type` and `--topic` take a name from `filters`, or part of one. `--from` and `--to` take YYYY-MM-DD.
- `--sort relevance` or `title` changes the order. `--limit` goes to 100; `more` in the answer gives the next `--offset`.
- Unknown types, topics and dates are errors. No match is an empty list. All commands take `--json`.

## Answering

- **Words match exactly**, in titles and descriptions as far as tested. "redundancies" finds five documents and
  "redundanc*" none. Before saying nothing was published, try other forms of the word with `--any`.
- **Macrons count.** "whanau" finds nothing and "whānau" six; "Maori" 63 and "Māori" 83. Give both spellings with `--any`.
  `meta.macrons` says when one is missing.
- **Give the link, not a summary of the document.** This skill does not read the PDFs. Open the link before saying what a
  paper decided or advised.
- `date` is the date the Commission lists, which can differ from the date on a document. About 35 old documents have none
  (null); a date search leaves them out. A null `url` means the site lists a document without a link.
- An aide memoire, briefing or report is advice. It is not a decision. A Cabinet minute records one.
- Some documents carry limits, such as non-publication orders. Read and respect them.
- This is one agency. For how fast agencies answer requests use `oia-statistics-nz`; for requests made through FYI use
  `fyi-oia-nz`.

## Terms

[CC BY 4.0](https://www.publicservice.govt.nz/terms-and-conditions-copyright) unless a document says otherwise. Credit the
Public Service Commission Te Kawa Mataaho.

## Resources

- `scripts/cli.py`, `scripts/skillbase.py`, `scripts/test_contract.py`, `scripts/smoke_test.py`
- `references/source-notes.md`: search form, page layout and checks
