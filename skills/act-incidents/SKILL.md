---
name: act-incidents
description: "Look up current incident listings in Canberra and the Australian Capital Territory by suburb or map box. Returns ACT Emergency Services Agency dispatch types, response statuses and update times. Excludes public warnings, precise addresses and safety advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "act"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "ACT Emergency Services Agency"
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
  thecolab.source_url: "https://data.esa.act.gov.au/feeds/esa-cap-incidents.xml"
  thecolab.allowed_domains: "data.esa.act.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ACT current incident listings

Read one [ACT Emergency Services Agency incident feed](https://data.esa.act.gov.au/feeds/esa-cap-incidents.xml).
Run from this directory

```bash
python3 scripts/cli.py
python3 scripts/cli.py --suburb Watson --json
python3 scripts/cli.py --bbox 149.1,-35.3,149.2,-35.2 --format geojson
```

- Start without filters for the suburb labels in this report. `--suburb`
  requires a whole label, ignoring case. Labels change as incidents leave
  the feed. A suburb missing from the snapshot returns an error.
- `--bbox west,south,east,north` filters locally by inclusive containment of
  the published circle centre. GeoJSON returns WGS84 points in longitude,
  latitude order in decimal degrees. Markers may represent entire suburbs.
  Do not treat them as exact locations or affected areas.
- Include agency, incident type, resource status, control status (null when
  unspecified), call and update times, report time and retrieval time.
  Dispatch times use ACT local time (AEST or AEDT) without explicit offsets.
  Preserve the report's own UTC offset. The response status describes
  resources allocated to a call. It does not establish a hazard level.
- Preserve the partial coverage notice, credit and
  [incident map link](https://data.esa.act.gov.au/?fullmap=true). Public
  dispatches can lag. Warnings and alerts are separate. An empty map box
  cannot establish safety. Totals and paging refer to one published report.

The [ESA licensing statement](https://data.esa.act.gov.au/be-emergency-ready/warnings-alerts)
allows sharing and adaptation under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Credit ACT Emergency Services Agency. The CLI extracts selected dispatch
fields and converts circles to points.

See `references/source-notes.md` for timestamp checks. Run `scripts/test_contract.py`
offline and `scripts/smoke_test.py` for a live check.
