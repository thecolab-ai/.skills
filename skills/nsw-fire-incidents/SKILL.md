---
name: nsw-fire-incidents
description: "Look up current incident listings from NSW Rural Fire Service Fires Near Me in Australia, including bushfires, grass fires and other callouts by council or map box. Returns alert levels, status, size and incident times. Excludes district forecasts, warning boundaries and safety advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "law-and-safety"
  thecolab.source_owner: "NSW Rural Fire Service"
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
  thecolab.source_url: "https://www.rfs.nsw.gov.au/feeds/majorIncidentsCAP.xml"
  thecolab.allowed_domains: "www.rfs.nsw.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW Fires Near Me incident listings

Read one [NSW RFS current incidents CAP report](https://www.rfs.nsw.gov.au/feeds/majorIncidentsCAP.xml).
From the skill folder run

```bash
python3 scripts/cli.py
python3 scripts/cli.py --council Cessnock --json
python3 scripts/cli.py --bbox 150,-34,152,-32 --format geojson
```

- Start without filters for the council labels in this report. `--council`
  matches the entire RFS label ignoring case. Labels change as incidents
  leave the report. An absent label gives an error.
- `--bbox minLon,minLat,maxLon,maxLat` filters locally by inclusive point
  containment in WGS84 decimal degrees. GeoJSON returns incident points in
  longitude, latitude order. The filter cannot test fire or warning extents.
  Unmapped locations can appear at the centre of a council area.
- Report the partial coverage warning, attribution, report time and individual
  update time with the RFS alert level, incident type, status, size (ha) and
  [Fires Near Me](https://www.rfs.nsw.gov.au/fire-information/fires-near-me)
  link. Preserve UTC offsets (NSW AEST or AEDT) and `Not Applicable` literally.
  The source can list non-fire incidents. An incident name may differ from
  its location. No match cannot establish safety or absence of incidents.
- This is a snapshot of listed incidents. It omits warning polygons,
  instructions, evacuation information and district fire bans. Point
  and incident updates can differ. `meta.feed_total` counts listings before
  filtering and `paging_complete` covers the single report only.

## Reuse

[Fires Near Me](https://www.rfs.nsw.gov.au/fire-information/fires-near-me)
specifically licenses current incidents under
[CC BY 3.0 Australia](https://creativecommons.org/licenses/by/3.0/au/).
The [feed page](https://www.rfs.nsw.gov.au/news-and-media/stay-up-to-date/feeds)
lists CC BY 4.0 generally, subject to exceptions. RFS disclaims accuracy and
reserves the right to prevent distribution. Preserve accompanying notices.
The CLI selects and reformats incident fields and converts circles to points.

© State of New South Wales (NSW Rural Fire Service). For current information go to www.rfs.nsw.gov.au.

See `references/source-notes.md` for timestamp and error handling. Run
`scripts/test_contract.py` offline and `scripts/smoke_test.py` for a live check.
