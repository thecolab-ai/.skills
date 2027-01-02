---
name: au-airport-traffic
description: "Look up monthly passenger and aircraft movements at major Australian airports and the national total. Use for inbound and outbound domestic, regional and international scheduled services since January 2009, excluding charters and live flight status."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "transport"
  thecolab.source_owner: "Bureau of Infrastructure and Transport Research Economics"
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
  thecolab.source_url: "https://www.bitre.gov.au/resource/aviation/airport-traffic-data"
  thecolab.allowed_domains: "www.bitre.gov.au,www.infrastructure.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian airport traffic

Read one historical calendar month of scheduled Regular Public Transport
(RPT) operations from [BITRE](https://www.bitre.gov.au/resource/aviation/airport-traffic-data).

```bash
python3 skills/au-airport-traffic/scripts/cli.py --month 2026-07 --airport Sydney
python3 skills/au-airport-traffic/scripts/cli.py --month 2026-07 --json
```

- Use YYYY-MM from 2009-01 to the workbook's last month. Omit
  `--airport` for the whole top 20 and the separate national series.
  Match a published name exactly, ignoring case. Use "All Australian
  Airports" for the national series, which includes smaller airports.
- Report inbound, outbound and total **movements** in counts. Keep
  domestic (including regional) and international separate. A domestic
  passenger counts at both endpoints. These counts cannot establish
  unique travellers. Excludes charters and other unscheduled activity.
- Keep the warning that airport data may be missing, partial or estimated.
  The selection of 20 airports can change across releases. Use the
  workbook's Notes for methodology. No live flight data.
- Include workbook link, release date, last published month
  (`meta.latest_data`), requested month and UTC retrieval time. The
  release may lag by months. No timezone conversion for report periods.
  One unpaged workbook with all matching rows returned. Invalid input
  or unknown month/name exits 2, blocked or limited 4, network error 5,
  inconsistent dates, schema or counts 6.

© Commonwealth of Australia. [Department copyright terms](https://www.infrastructure.gov.au/utilities/copyright.aspx)
require attribution and apply CC BY 4.0 where marked. No CC marking
verified for this workbook. Check reuse rights before redistribution.
See [source notes](references/source-notes.md).
