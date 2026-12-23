---
name: sa-river-murray-levels
description: "Look up daily River Murray and Lower Lakes water levels in South Australia by station, town or lock, including separate upstream and downstream readings in metres AHD. No forecasts, flow rates, depths or flood advice."
license: MIT
compatibility: "Requires Python 3.10+, Australia/Adelaide time zone data and network access for live data"
metadata:
  thecolab.category: "environment"
  thecolab.source_owner: "Government of South Australia (WaterConnect)"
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
  thecolab.source_url: "https://www.waterconnect.sa.gov.au/River-Murray/SitePages/Daily.aspx"
  thecolab.allowed_domains: "www.waterconnect.sa.gov.au,apps.waterconnect.sa.gov.au,creativecommons.org"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# South Australian River Murray water levels

Search the [WaterConnect daily water levels](https://www.waterconnect.sa.gov.au/River-Murray/SitePages/Daily.aspx) with `scripts/cli.py`. Use for published station elevations only.

```bash
python3 scripts/cli.py --station "Lock 6"
python3 scripts/cli.py --station Renmark --json
python3 scripts/cli.py --json
```

- A case-insensitive substring matches either the displayed station name or feed field. Keep upstream and downstream readings separate. Omit the filter for all known stations. Unknown names produce an error.
- Report `level_m_ahd` in metres relative to Australian Height Datum (m AHD). This is an elevation. It does not establish depth, flow, clearance, flood risk or safety. A null is unknown. The `reading` field distinguishes a blank from an absent station. A numeric zero is a reading.
- Cite the source URL, `meta.latest_data` and UTC retrieval time. The site says it updates daily at 11 am. The date is interpreted in Australia/Adelaide (ACST or ACDT). Use the date as given. Yesterday's report is marked “previous day” and older reports fail. Exact measurement times are unknown.
- The daily JSON has no pagination. `total_stations` covers the known union of the webpage and feed stations. `returned` counts matching stations including unknowns. `reported_in_results` counts only numeric readings.

Credit WaterConnect, © Crown in right of the State of South Australia. The [site footer](https://www.waterconnect.sa.gov.au/River-Murray/SitePages/Daily.aspx) licenses content under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) except the Piping Shrike emblem, images and trademarked material. Indicate any changes including filtering and expanded labels. See [source notes](references/source-notes.md).
