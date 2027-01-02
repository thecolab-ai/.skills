---
name: nz-volcano-eruptions
description: "Search the Smithsonian Global Volcanism Program catalogue of historical New Zealand eruptions by volcano or reported start year. Includes uncertain events, date ranges and qualifiers, volcanic explosivity index (VEI) and evidence. No live volcano alerts, risk levels or forecasts."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "Smithsonian Institution Global Volcanism Program"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://webservices.volcano.si.edu/geoserver/GVP-VOTW/wfs"
  thecolab.allowed_domains: "webservices.volcano.si.edu"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Historical volcano eruptions in New Zealand

Use the Smithsonian [Global Volcanism Program](https://volcano.si.edu/volcanolist_countries.cfm?country=New+Zealand)
for catalogue entries. For New Zealand volcanic alert levels use `geonet-nz`.

```bash
python3 skills/nz-volcano-eruptions/scripts/cli.py --volcano Whakaari --year 2019
python3 skills/nz-volcano-eruptions/scripts/cli.py --volcano Taupō --json
python3 skills/nz-volcano-eruptions/scripts/cli.py --volcano Tarawera --year 1886 --json
python3 skills/nz-volcano-eruptions/scripts/cli.py --year -9850 --json
```

- Omit both filters to list all returned Holocene entries. The volcano
  filter matches part of a GVP name, ignoring case, macrons, a leading
  Mount or Mt and differences between slashes, dashes and spaces.
  If no directory name matches, it searches the recorded activity area
  instead. For `meta.matched_field` of `area`, quote both the area and the
  parent volcano (e.g. Tarawera under Okataina). Areas can be missing.
  A lack of matches cannot establish that an eruption never happened.
- Year matches the catalogue start year exactly. Negative years are BCE.
  No interval expansion or time zone conversion. Keep each year and day
  modifier and both uncertainty fields. A central date with uncertainty
  is not an exact date. A missing end date cannot confirm ongoing activity.
- Quote the volcano and eruption numbers, activity type, evidence and
  recorded area where available. Keep confirmed and uncertain entries
  separate. VEI is the dimensionless volcanic explosivity index. Retain
  the maximum and modifier together. Zero differs from unknown.
- Include both query URLs, UTC retrieval time, matches, total eruption
  records, paging state and any skipped records. `latest_data` is the
  newest readable start year across the NZ search. Two complete WFS
  responses do not guarantee that the historical record is complete.

Credit the Smithsonian Institution, Global Volcanism Program,
[Volcanoes of the World](https://volcano.si.edu/database/webservices.cfm).
[GVP terms](https://volcano.si.edu/gvp_termsofuse.cfm) state CC0 unless
otherwise noted and request acknowledgement and a link.
See [source notes](references/source-notes.md).
