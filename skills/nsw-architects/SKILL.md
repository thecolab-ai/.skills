---
name: nsw-architects
description: "Check New South Wales architect records in Australia. Search a business or trading name for nominated architects, or a registration number for individual category and locality. No insurance verification, contact details or advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "public-data"
  thecolab.source_owner: "NSW Architects Registration Board"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.architects.nsw.gov.au/architects-register"
  thecolab.allowed_domains: "www.architects.nsw.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW architects and firms

Search the [NSW Architects Registration Board](https://www.architects.nsw.gov.au/architects-register)
for personal purposes. Use a firm or trading name, or pass an individual's
numeric Board registration number to `--registration`. Profile URLs use a
separate internal ID. Do not treat it as a registration number.

```bash
python3 skills/nsw-architects/scripts/cli.py --firm "BVN"
python3 skills/nsw-architects/scripts/cli.py --firm Architects --page 2 --json
```

- A firm search returns the business name including trading text, the
  nominated architect and locality per row. Keep multiple rows for one firm.
  The Board can ignore spaces and punctuation and return similar names.
- A number lookup gives the individual name, number, category and locality.
  Quote the category exactly. No determination of identity, insurance or
  authority to perform work. Null fields and missing records mean unknown.
- Follow `next_page` from page 1 until null. The site gives page counts.
  `total` is unknown until the final page and then counts rows based on
  page size and final page length. Pages can shift. Include the Board URL
  and UTC retrieval time. The register gives no verified data date.

The [copyright notice](https://www.architects.nsw.gov.au/copyright) allows
personal reproduction. Seek formal permission from the Registrar for other
purposes, including commercial reuse. The [disclaimer](https://www.architects.nsw.gov.au/disclaimer)
gives no guarantee of accuracy, currency or completeness. See
[source notes](references/source-notes.md).

Board robots.txt excludes /api/. This lookup uses public register forms outside that path.
