---
name: nsw-complying-development
description: "Check a complying development certificate application by CDC number in New South Wales, Australia, or list CDC lodgements by date range and council area. Returns recorded status, building classes, dwelling counts and costs. Excludes ordinary DAs, addresses and certificate files."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "housing-and-property"
  thecolab.source_owner: "NSW Department of Planning, Housing and Infrastructure"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://api.apps1.nsw.gov.au/eplanning/data/v0/OnlineCDC"
  thecolab.allowed_domains: "api.apps1.nsw.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW complying development certificates

Read NSW Planning Portal CDC applications by portal number or lodgement
date. Run from the skill folder.

```bash
python3 scripts/cli.py --cdc CDC-293591
python3 scripts/cli.py --from 2026-12-01 --to 2026-12-01 --council 'Penrith City Council' --size 3
python3 scripts/cli.py --from 2025-11-03 --to 2025-11-03 --page 2 --size 2 --json
```

- Use `--cdc` for one portal number. Alternatively use inclusive NSW dates
  spanning up to 31 days since January 2019, optionally with a full council
  name. Equivalent dash and space variants are sent together for hyphenated
  names. A council indicates the area. A private certifier may handle a CDC.
- Keep submission, lodgement and determination dates distinct. Report
  application status separately from the acceptance label. An accepted application
  may still be under assessment. The feed cannot establish current validity,
  entitlement to build or compliance. Ordinary development applications
  are in the separate `nsw-development-applications` skill.
- Include suburb, building classes, development types, dwelling counts,
  storeys and reported AUD costs where present. Keep missing values unknown
  and retain reported zeroes. Street addresses and certifier details are omitted.
- Quote the source URL, record update time and UTC retrieval time. Portal
  timestamps have no explicit offset. Records can lag and coverage before
  mandatory council use on 1 July 2021 can be incomplete.
- For date searches start with `--page 1` and keep `--size` (1–100, default
  20) and filters fixed. Report page and total. Follow `meta.next_page` until
  null, checking for duplicates or changing totals between calls.
  Totals include any unreadable rows named in `meta.skipped`. Report their
  `skipped_count` with the page and avoid claiming complete coverage.
  If `meta.unreadable_fields` lists a submission date or acceptance label,
  report it as unknown. Other fields on that application remain available.

[Data.NSW Online CDC Data API](https://data.nsw.gov.au/data/en/dataset/online-cdc-data-api)
lists Creative Commons Attribution. Credit NSW Department of Planning,
Housing and Infrastructure and note filtering and field selection.
See `references/source-notes.md` for checks and limitations.

A verified empty application search exits 0 with `results: []`. A wholly unreadable page exits 6.
