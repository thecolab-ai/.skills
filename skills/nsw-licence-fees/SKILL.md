---
name: nsw-licence-fees
description: "Look up New South Wales, Australia driver and rider licence fees, renewals, tests, NSW Photo Cards, motorcycle courses, provisional exemption letters and mobility parking permit fees. Published tables only, no individual eligibility or bill."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "transport"
  thecolab.source_owner: "State of New South Wales"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.nsw.gov.au/driving-boating-and-transport/driver-and-rider-licences/fees"
  thecolab.allowed_domains: "www.nsw.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW driver and rider licence fees

Choose a table from the skill folder.

```bash
python3 scripts/cli.py licence
python3 scripts/cli.py tests --json
python3 scripts/cli.py mobility --json
```

- `licence` includes driver, rider and national heavy vehicle licence terms,
  replacements and interstate transfers. Keep the ten-year restriction.
- `tests` distinguishes online attempts from in-person charges.
  `training` covers the Motorcycle Rider Training Scheme.
- `photo` gives NSW Photo Card issue, renewal and replacement by customer
  type. `exemptions` covers provisional licence letters. `mobility`
  includes permit concessions and replacement exceptions.
- Return AUD prices with their full conditions and `meta.notes`, including
  any source GST text. Cite `meta.latest_data` (effective date in NSW),
  source, UTC retrieval time and any age warning. JSON lists every item
  in the selected table with the source fee column labels.
- Excludes handbooks, log books, information requests and separate
  concession schedules. No personal quote or calculation.

© State of New South Wales. For current information go to www.nsw.gov.au.
[CC BY 4.0 with exceptions](https://www.nsw.gov.au/nsw-government/about-website/copyright)
including third-party material, symbols and logos. The CLI extracts
selected tables and normalises spacing. See `references/source-notes.md`.
