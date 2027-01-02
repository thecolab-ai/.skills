---
name: au-interconnector-flows
description: "Read Australian electricity interconnector flows for the latest five-minute NEM dispatch interval. Look up metered and cleared MW, directions, losses and signed dispatch limits on Basslink, QNI and other cross-border links. Excludes energy totals and available transfer capacity."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw,vic,qld,sa,tas"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "Australian Energy Market Operator (AEMO)"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://nemweb.com.au/Reports/Current/DispatchIS_Reports/"
  thecolab.allowed_domains: "nemweb.com.au"
  thecolab.last_verified: "2026-12-26"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian interconnector flows

Use Python 3 and the standard library to read the latest [NEM dispatch
report](https://nemweb.com.au/Reports/Current/DispatchIS_Reports/).
Omit `--link` for all seven interconnectors. Accept an exact ID or name
from the output, ignoring case, accents, quotes, spaces and dashes.

```bash
python3 skills/au-interconnector-flows/scripts/cli.py
python3 skills/au-interconnector-flows/scripts/cli.py --link Basslink --json
```

- Quote the five-minute interval end in AEST (UTC+10 all year) and
  retrieval in UTC. Metered MW is the reading at run start. Cleared MW
  and associated losses describe the dispatch solution.
- Quote signed energy export and import limits in MW as published for
  that interval. Both can have the same sign. Leave null limits unknown.
  Flag skipped rows and unavailable links.
- Preserve the sign and positive direction when giving raw MW.
  For example, a negative metered flow on Basslink means Victoria
  to Tasmania. At zero, report zero without assigning a direction.
  Do not convert a single observation to an energy total or use
  it as a transfer limit. See [source notes](references/source-notes.md).

[AEMO copyright permissions](https://www.aemo.com.au/privacy-and-legal-notices/copyright-permissions)
allow use for any purpose with accurate attribution of AEMO and its material.
Confidential and third-party-owned commissioned reports are excluded.
Credit Australian Energy Market Operator, NEM DispatchIS, including the
fixture excerpt for 23 December 2026 ending 22:10 AEST.
