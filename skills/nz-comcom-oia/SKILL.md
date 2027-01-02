---
name: nz-comcom-oia
description: "Search the Commerce Commission's register of Official Information Act (OIA) responses it has already released: 439 since 2018, on complaints about businesses, supermarkets, lenders, telcos, fuel and more, with date, reference, category and the document link. Use for 'has ComCom released complaints data about chatbots', 'OIA response 26.041', 'latest Commerce Commission OIA releases', 'OIAs on grocery regulation'. Searches titles, not the text inside the PDFs, and does not file requests. For ComCom cases, decisions and news use nz-comcom; for requests made in public through FYI use fyi-oia-nz."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "government"
  thecolab.source_owner: "Commerce Commission"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.comcom.govt.nz/about-us/requesting-official-information/oia-register/"
  thecolab.allowed_domains: "www.comcom.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Commerce Commission OIA register

The Official Information Act responses the Commerce Commission has chosen to publish: title, date,
reference, category and a link to the document. No key. Standard library only.

```bash
python3 skills/nz-comcom-oia/scripts/cli.py search chatbots
python3 skills/nz-comcom-oia/scripts/cli.py search supermarket complaints --json
python3 skills/nz-comcom-oia/scripts/cli.py search lenders --loose --limit 10
python3 skills/nz-comcom-oia/scripts/cli.py recent --category Grocery --from 2026-01-01 --json
python3 skills/nz-comcom-oia/scripts/cli.py get 24.113
python3 skills/nz-comcom-oia/scripts/cli.py categories
```

## Reading the answer

- **Only titles are searched**, by the site and here. Try other words ("lender", "credit", "loan")
  before saying nothing has been released.
- `search` returns titles that have all the words, newest first. The site's own search is fuzzy: "lenders"
  also brings back "letters". Those extra hits are left out and counted in
  `meta.loose_matches_left_out`; `--loose` lists them, marked `loose`.
- A complete empty search means no matching title was found. **It does not mean no such information exists**: the register is
  a selection, and responses about open investigations are generally not published.
- `reference` is as printed. One response can answer several requests, and `get` finds it by any of them.
- `category` is null for about 26 older responses, so a category filter misses them.
- Say "complaints about", not "breaches by". A complaint is an allegation. Follow `document_url` for what was released.
- `meta.complete` is false when `--limit` cut the list or part of the register could not be read.

## Limits

- The text of the documents is not read. They are PDFs, often redacted; do not repeat personal details from them.
- This skill cannot make a request. The register page gives the Commission's contact details.
- For ComCom cases, decisions and news use `nz-comcom`. For requests made in public use `fyi-oia-nz`.
- [CC BY 4.0](https://www.comcom.govt.nz/using-our-website/copyright/) excludes identified third-party material. Credit the Commerce Commission.

Exit codes: 2 unknown category or bad reference, 4 blocked, 5 source down, 6 source changed.
See [references/source-notes.md](references/source-notes.md). Check with
`scripts/test_contract.py` (offline) and `scripts/smoke_test.py` (live).
