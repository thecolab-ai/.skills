---
name: nz-genesis-hydro
description: "Look up Genesis hydro lake levels, river and spill flows, hourly rainfall, turbidity and seven-day figures around Tongariro, Waikaremoana and Tekapo in New Zealand. Filter by site or power scheme. No forecasts, release schedules or safety assessments."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "waikato,hawkes-bay,canterbury,manawatu-whanganui"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "Genesis Energy"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://gesakentico.blob.core.windows.net/genesis/WebGraphs/SummaryTable.xml"
  thecolab.allowed_domains: "gesakentico.blob.core.windows.net"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Genesis Energy hydro readings

Read the [Genesis monitoring tables](https://www.genesisenergy.co.nz/about/generation/rivers-lakes-and-rainfall) from their [public XML](https://gesakentico.blob.core.windows.net/genesis/WebGraphs/SummaryTable.xml). Run from the skill folder.

```bash
python3 scripts/cli.py --scheme tekapo
python3 scripts/cli.py --site 'Tūrangi' --json
python3 scripts/cli.py --kind turbidity --site Poutū --json
python3 scripts/cli.py --scheme waikaremoana --kind level --json
```

Combine optional filters. Schemes are tongariro, waikaremoana and tekapo. Filters ignore case, macrons, quotes and dash styles. Site substrings accept full river names, abbreviated gauge labels and Lake Takapō for Lake Tekapo. One site can have multiple measurements. Unknown selections exit 2.

The default groups are rain, flow, spill and level. Use `--kind turbidity` explicitly for Poutu Canal Diversion. Its XML unit is unknown. Preserve that qualification for the last-hour value and seven-day maximum. Report skipped_count and the affected gauges if partial.

- Preserve each `measured_at`, `freshness`, unit and the UTC retrieval time. The feed gives no UTC offset. Pacific/Auckland is assumed. A date alone or a local clock affected by the daylight saving transition leaves age unknown. Readings older than 90 minutes or more than five minutes ahead are flagged. Report those as dated readings with current conditions unknown.
- For rain give the last hour and seven-day total in mm. Flow and spill use m³/s. Lake levels use metres. Only Stage MASL explicitly identifies sea level. For these three kinds give the seven-day maximum separately with its own time. Compare levels only at the same gauge.
- These readings cannot establish safe access, future conditions or planned releases. Hydro operations can change flows. Preserve the [Genesis limitations](https://www.genesisenergy.co.nz/about/generation/rivers-lakes-and-rainfall/lake-tekapo-lake-level).

Genesis Energy supplies hydrology for general information only and disclaims accuracy and completeness. [Its terms page](https://www.genesisenergy.co.nz/terms) lists customer terms. No open licence for the readings was found. Credit Genesis and check reuse rights. See [source notes](references/source-notes.md).

The storage host returned HTTP 400 for robots.txt, so crawl rules are unknown.
