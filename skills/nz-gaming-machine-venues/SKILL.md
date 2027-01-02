---
name: nz-gaming-machine-venues
description: "Look up New Zealand Class 4 gaming machine venues and licensed pokie counts by venue or council area in DIA’s latest quarterly list. No grants, casino machines, current availability or gambling advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "government"
  thecolab.source_owner: "Department of Internal Affairs"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://catalogue.data.govt.nz/dataset/class-4-gambling-venue-and-gaming-machine-numbers-quarterly-lists"
  thecolab.allowed_domains: "catalogue.data.govt.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "degraded"
  thecolab.maintainer: "@adam91holt"
---

# Class 4 gaming machine venues

Use the [DIA quarterly lists](https://catalogue.data.govt.nz/dataset/class-4-gambling-venue-and-gaming-machine-numbers-quarterly-lists)
to look up licensed Class 4 venues and machine counts at the latest published
quarter end. For grant recipients and distributions see class4-grants-nz.

Run from the library root. The catalogue refuses some cloud servers. Run
from a home connection. This reads the public dataset page and its
latest workbook. [Crawl guidance](https://catalogue.data.govt.nz/robots.txt)
excludes the API path.
Allow at least ten seconds between requests, including separate invocations.

```bash
python3 skills/nz-gaming-machine-venues/scripts/cli.py --area "Porirua City" --limit 3
python3 skills/nz-gaming-machine-venues/scripts/cli.py --venue "Ashburton RSA" --json
```

- Search a venue name by substring or a territorial authority by its exact
  label. Case, accents, quotes and dash variants are ignored. Use
  `--area Auckland` for all Auckland Council local areas together or a full
  label such as `Auckland Council - Māngere - Ōtāhuhu` for one. Combine filters
  to narrow results. Without filters totals cover the national workbook.
- Give the quarter end (NZ calendar date), workbook URL and UTC retrieval
  time. These are counts of licensed electronic gaming machines. A venue
  may have a published zero. The separate `jackpots` field is the workbook’s
  “Count of Jackpot” for that venue. A missing match leaves the count unknown.
  No real-time availability, current licensing, profits or casino data.
- `meta.total` and `machines_in_matches` cover all matches. `returned` counts
  rows on this page. If `skipped_count` is positive, name the `skipped`
  venues and label totals incomplete. A miss then exits 6. Use `--offset`
  with `next_offset` until null, keeping filters and release unchanged. Limit defaults to 10, maximum 50.
- Exit 2 covers filter misses in a populated file or invalid arguments, 4 blocked or rate limited,
  5 unavailable and 6 changed or incomplete data. Stop on rate limits.

Credit the Department of Internal Affairs, © Crown copyright. [DIA's copyright
notice](https://www.dia.govt.nz/Legal-Copyright-Index) uses [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
for its site material, excluding third-party rights. Attribute in writing,
avoid misleading use and identify changes. The catalogue licence field is
blank. Confirm reuse rights for this workbook. The CLI flattens address
lines, selects fields and totals counts. See [source notes](references/source-notes.md).
