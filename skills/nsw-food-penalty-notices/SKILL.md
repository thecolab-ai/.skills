---
name: nsw-food-penalty-notices
description: "Search the NSW Food Authority penalty notice register in Australia by trading name, suburb or council. Read alleged offence details and penalty amounts by notice number. Excludes prosecutions, inspections and current hygiene ratings."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "law-and-safety"
  thecolab.source_owner: "NSW Food Authority"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.foodauthority.nsw.gov.au/offences/penalty-notices"
  thecolab.allowed_domains: "www.foodauthority.nsw.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW food penalty notices

Use Python 3.10+ from the skill folder with network access.

```sh
python3 scripts/cli.py search "Crows Nest" --pages 2 --json
python3 scripts/cli.py search --council "City of Sydney" --json
python3 scripts/cli.py notice 3274584538
```

Search the [NSW register](https://www.foodauthority.nsw.gov.au/offences/penalty-notices)
by substring of trading name or suburb. Use `--council` for a council substring,
alone or to narrow a search. These local filters ignore case, accents, quotes
and dash styles.
It reads the first 50 notices by default. Use `--pages` from 1 to 25 to scan
more. Report matches alongside scanned and total counts. Unless
`paging_complete` is true, unscanned pages or skipped notices may contain more matches.
Report `meta.skipped_count` and `meta.skipped` (notice numbers or row positions)
when present. The scanned count includes skipped rows.
A missing name says nothing about compliance.

Use a returned number to read the allegation, circumstances, penalty in
Australian dollars, issuing authority and dates. The CLI omits the party
served and street address. Both commands accept `--json`. Dates are NSW
calendar dates. In JSON, `meta.latest_data` is the register update date
for search or the date served for a notice. A detail page alone cannot
confirm current inclusion. Retrieval times are UTC. Updates over 28 days old carry a warning.
Inconsistent pages, blocks and missing fields can cause errors.

These are allegations. They establish neither conviction nor current
conditions. Ownership may change. The Authority [updates the register
weekly](https://www.foodauthority.nsw.gov.au/offences/subject-to-change)
and may change or remove entries. Notices generally remain for 12 months
from first eligible publication.

## Reuse

Includes material © State of New South Wales through the NSW Food Authority,
sourced from NSW Food Authority, www.foodauthority.nsw.gov.au.

The [copyright notice](https://www.foodauthority.nsw.gov.au/copyright)
permits reuse for any purpose with attribution, subject to exceptions
including other owners' content, branding, logos, styles and material marked
otherwise. Advertising requires permission. Retain the attribution above.

See [source notes](references/source-notes.md) for paging and field checks.

A search with no matches exits 0 only after scanning the whole register. An incomplete scan with no matches or an unverifiable register exits 6.
