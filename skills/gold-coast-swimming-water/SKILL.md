---
name: gold-coast-swimming-water
description: "Check the City of Gold Coast, Queensland, Australia water quality prediction and most recent enterococci sample by monitored swimming site. Includes beaches, creeks and lagoons. No closure checks, swimming advice or all-clear."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.place: "gold-coast"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "City of Gold Coast"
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
  thecolab.source_url: "https://admin.cogc.envirosys.net.au/esys/rest/dataview/findDataByDataViewName?name=WEB_Wet_Weather_Alerts_24hours"
  thecolab.allowed_domains: "admin.cogc.envirosys.net.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Gold Coast swimming water

Run in the skill folder. Omit the filter for the full list of reporting
locations. Use the exact site name, ignoring case.

```sh
python3 scripts/cli.py
python3 scripts/cli.py --site "Currumbin Rock Pools" --json
```

Quote the City of Gold Coast prediction category with its `as_at` time,
source URL and UTC retrieval time. Keep the separately dated lab result
(`sampled_at`, `sample_grade`, enterococci CFU per 100 mL and sampling
conditions) distinct. Both local dates assume Queensland AEST, UTC+10 all
year, because the service omits offsets. This lookup excludes closures
and other hazards. Never infer swimming suitability.

- Council updates predictions every four hours. A prediction over six
  hours old is withheld (`prediction_stale`, null). “Forecast unavailable”
  is a council category. Neither indicates low pollution.
- Routine samples rotate every 18 days. Flag older samples explicitly.
  Even recent samples describe the sampling time only.
- JSON gives `results` and `meta`. One response covers the rolling feed.
  Check `source_records`, `reporting_sites`, `returned` and `paging_complete`.
  `latest_data` is the latest returned report time.
- Exit 2 means invalid input or absent site, 4 blocked or limited,
  5 network failure, 6 incomplete, invalid or changed data.

[Council map and sampling notes](https://www.goldcoast.qld.gov.au/Services/Water-sewerage/Water-quality/Recreational-water-quality).
© Council of the City of Gold Coast. [Terms of use](https://www.goldcoast.qld.gov.au/Terms-of-Use)
restrict use, copying, storage, modification and distribution without
permission except as permitted under the Copyright Act 1968. No open
licence assumed. See [source notes](references/source-notes.md).
