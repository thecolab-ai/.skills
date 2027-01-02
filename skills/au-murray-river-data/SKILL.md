---
name: au-murray-river-data
description: "Read Australian River Murray and tributary flow rates, water levels, volumes, water temperatures, salinity and barrage gate counts by site or river. Includes update times where listed. No forecasts, flood warnings or advice."
license: MIT
compatibility: "Requires Python 3.10+, Australia/Sydney timezone data and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "Murray–Darling Basin Authority"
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
  thecolab.source_url: "https://riverdata.mdba.gov.au/list-view"
  thecolab.allowed_domains: "riverdata.mdba.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# River Murray observations

Run from the skill folder. Omit the case-insensitive site or river
substring to read every site in the [MDBA list](https://riverdata.mdba.gov.au/list-view).
Full names such as "River Murray" or "Darling River" match the corresponding
river column. A numbered lock query such as "Lock 1" matches the whole number.

```bash
python3 scripts/cli.py --search "Hume Dam"
python3 scripts/cli.py --search Burtundy --json
python3 scripts/cli.py --json
```

MDBA sometimes refuses cloud servers or returns an empty page, even on a
home connection. Try again later from a home connection if this happens.

Quote the site, river, units, individual UTC observation times, retrieval
time and source link. These are provisional, uncorrected field data.
The list is unsuitable for flood information. An alert or forecast icon
only flags the site link. This skill does not read warnings or forecasts.

- Levels are metres. Check `level_datum` before comparing heights across sites.
- Flow is ML/day and storage volume is GL. Both can be calculated by MDBA.
- Water temperature is °C. Salinity is electrical conductivity at 25 °C in μS/cm.
- N/M means not measured. Null or unverified readings are unknown. Preserve
  reported zeros. Barrage gates show open and total counts with unknown age.

Report any partial coverage, withheld values and readings over 24 hours old.
`meta.latest_data` is the newest verified reading returned, not a common
update time. A missing match gives an error. See [source notes](references/source-notes.md).

Murray–Darling Basin Authority. 2026. [River Murray Data](https://riverdata.mdba.gov.au/list-view).
© Murray–Darling Basin Authority 2026. [Copyright terms](https://www.mdba.gov.au/about-us/accountability-and-reporting/website-information/copyright)
allow CC BY 4.0 reuse unless otherwise specified. Attribute the Authority
and authors and indicate changes. The Coat of Arms, logos and separately
licensed or third-party material are excluded.

A search with no match and skipped sites exits 6.
