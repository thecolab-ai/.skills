---
name: nz-ipca-reports
description: "Find New Zealand Independent Police Conduct Authority (IPCA) investigation reports by year, page and words in the title. Returns publication dates, official pages and linked public reports. Excludes complaint status, incident-date searches and legal findings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "law-and-safety"
  thecolab.source_owner: "Independent Police Conduct Authority"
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
  thecolab.source_url: "https://www.ipca.govt.nz/Site/publications-and-media/2026-reports-on-investigations/"
  thecolab.allowed_domains: "www.ipca.govt.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ IPCA investigation reports

Use the [Independent Police Conduct Authority index](https://www.ipca.govt.nz/Site/publications-and-media/2026-reports-on-investigations/)
to find published reports, including public summary reports. From this
skill directory, read one page per call.

```bash
python3 scripts/cli.py 2026 --title Matamata --json
python3 scripts/cli.py 2026 --page 2 --title "breath test"
python3 scripts/cli.py 2025 --title yacht --json
```

- Select a publication year from 2021 to the current NZ year. Pages
  start at 1. Omit `--title` for every report on the chosen page.
  Title matching ignores case, accents, quotes and dash styles on that page.
- Give the source URL, page, pages, `page_count` entries checked and
  `returned` matches. Multi-page years have unknown total and stay
  partial even when `next_page` is null. Listings can move across
  pages. Never claim a full-year search from one partial page.
- Cite each result's publication date, title, page link and document
  label and link. Include `media_statement_url` if a separate statement
  is linked. A public summary may omit findings. Some titles name
  people. The script does not read PDFs. Avoid inferring incident dates,
  guilt, complaint outcomes or ongoing proceedings from titles.
- Calendar dates have no stated time zone. `latest_data` is the newest
  verified publication on the page before filtering. The index refresh time is
  unknown. Include UTC retrieval time.
- Give `skipped_count` and `skipped` for malformed entries. A miss with
  skipped entries or a page without verified reports exits 6. Invalid
  input or a miss on a fully checked page exits 2. Blocked requests exit 4,
  unavailability 5 and unverifiable years, pager or entries 6. A new
  year without a numbered pager is unsupported.

The index footer states © IPCA. No open licence or commercial reuse
permission was found for the index. Check rights before redistribution.
See the [privacy statement](https://www.ipca.govt.nz/Site/Privacy.aspx)
and [source notes](references/source-notes.md).
