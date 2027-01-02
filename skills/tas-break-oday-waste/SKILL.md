---
name: tas-break-oday-waste
description: "Look up Tasmania’s Break O’Day waste transfer stations by town, including regular opening hours, EFTPOS listings and waste accepted or excluded with conditions. No fee quotes or live opening status."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "tas"
  thecolab.place: "break-oday"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "Break O’Day Council"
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
  thecolab.source_url: "https://www.bodc.tas.gov.au/property/waste/"
  thecolab.allowed_domains: "www.bodc.tas.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Break O’Day waste transfer stations

Run from the skill folder for the [council’s waste transfer station tab](https://www.bodc.tas.gov.au/property/waste/).

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --town Scamander
python3 scripts/cli.py --town 'Ansons Bay' --json
```

- Omit the town for all six sites or match the whole town name ignoring case.
  Preserve location notes and printed hours in Australia/Hobart local time.
  Holiday information can be incomplete. Never infer live opening.
- Report material names with all conditions, exclusions and the council
  notice in `meta.station_notices`. An unlisted material is unknown.
  EFTPOS is true when listed and null otherwise. No fees, seasonal offers,
  independent guidance or approval checks are provided by this lookup.
- Include the council link, page modification and UTC retrieval times.
  The page date does not establish when each site was last checked.

© Break O’Day Council. The [disclaimer](https://www.bodc.tas.gov.au/disclaimer/)
limits material to general personal use only, gives no warranty of accuracy
or currency and calls for independent verification. No commercial reuse.
See [source notes](references/source-notes.md).
