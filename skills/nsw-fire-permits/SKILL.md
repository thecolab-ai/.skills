---
name: nsw-fire-permits
description: "New South Wales, Australia fire permits. Read the council table of Yes or No flags published by NSW RFS for Rural Fire districts. Excludes Fire and Rescue districts, property checks, permit applications, ban status and advice on lighting a fire."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "law-and-safety"
  thecolab.source_owner: "NSW Rural Fire Service"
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
  thecolab.source_url: "https://www.rfs.nsw.gov.au/fire-information/bush-fire-danger-period"
  thecolab.allowed_domains: "www.rfs.nsw.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---


# NSW RFS fire permit table

Use for the published [council flags](https://www.rfs.nsw.gov.au/fire-information/bush-fire-danger-period)
in **Rural Fire districts only**. Never use a council result to identify the
district of a property, decide whether a particular activity needs a permit
or authorise a burn. A No entry does not give permission to light a fire.

```bash
python3 scripts/cli.py --council "Blue Mountains"
python3 scripts/cli.py --council Bellingen --json
```

- Exact labels take priority. A unique shorter name such as `Parramatta`
  also works. Repeat the published council label in the answer. Unknown or
  ambiguous names give an error. Omit the filter for the whole table.
- Report `meta.skipped_count` and `meta.skipped` if any flags were unverifiable.
  A lookup for a skipped council gives a source error. Keep any published
  `meta.statutory_period` with its local variation caveat.
- Keep the label, original Yes or No flag and RFS scope together with the
  warning. RFS distinguishes Fire and Rescue districts, where permits are
  required year round. Activities can have exceptions or additional rules.
  Total Fire Bans suspend permits. This lookup gives no daily ban information.
- Cite the page modification date, source URL, attribution and UTC retrieval
  time. Individual flag dates are unknown. Dates follow the NSW calendar
  (Australia/Sydney with daylight saving). The source can refuse cloud
  servers. Report access errors as unknown.

## Reuse

[NSW RFS copyright and disclaimer](https://www.rfs.nsw.gov.au/about-us/privacy)
lists CC BY 4.0 with exceptions for marks, third-party and separately licensed
content. Its disclaimer limits copying and display to unaltered information
and requires permission for retransmission, distribution or commercial use.
Keep the source information intact and check permission before reuse.
See [source notes](references/source-notes.md).

© State of New South Wales (NSW Rural Fire Service). For current information go to www.rfs.nsw.gov.au.

NSW RFS robots.txt excludes search, /funnelback and /static-feeds while leaving the bush fire danger period page accessible.
