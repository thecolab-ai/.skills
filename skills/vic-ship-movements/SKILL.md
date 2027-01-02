---
name: vic-ship-movements
description: "Check Melbourne and Geelong ship movements in Victoria, Australia. Returns expected and actual arrivals or departures, ships in port, berths and ETDs from Ports Victoria. Excludes Hastings, passenger check-in times and live positions."
license: MIT
compatibility: "Requires Python 3.10+, Australia/Melbourne timezone data and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "vic"
  thecolab.category: "transport"
  thecolab.source_owner: "Ports Victoria"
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
  thecolab.source_url: "https://ports.vic.gov.au/marine-operations/ship-movements/"
  thecolab.allowed_domains: "ports.vic.gov.au,www.vic.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Melbourne and Geelong ship movements

Use `scripts/cli.py` for one read of the combined [Ports Victoria board](https://ports.vic.gov.au/marine-operations/ship-movements/).
Choose `arrivals` or `departures` for expected movements, adding `--actual`
for recorded ones. Choose `in-port` for ships listed in port, their berth,
arrival, estimated time of departure (ETD) and destination.

```bash
python3 skills/vic-ship-movements/scripts/cli.py arrivals --ship "Spirit of Tasmania"
python3 skills/vic-ship-movements/scripts/cli.py departures --actual --json
python3 skills/vic-ship-movements/scripts/cli.py in-port --json
```

- Keep the board label with each time. The site gives **Fawkner Beacon**
  for Melbourne and **Point Richards** for Geelong. Keep Melbourne local
  AEST or AEDT offsets. Do not infer berth, boarding or check-in times.
  The source does not assign a separate port field to each row.
- `--ship` matches a substring ignoring case. Return all matching names
  as listed, including suffixes. `origin` and `to` are the From and To
  columns. A location can be a berth, anchorage or another port.
- The hourly board is a partial snapshot with no guaranteed time range.
  `meta.latest_data` is the board update time, retrieval is in UTC.
  `total` is all matches in the selected table, in source order. The
  unpaged table can include past estimates. No match means unknown.
- Exit 2 means invalid input or no match, 3 missing time zone data,
  4 blocked or rate limited, 5 network failure and 6 stale or malformed data.

Source adapted from Ports Victoria. © Copyright State Government of Victoria.
The linked [copyright notice](https://www.vic.gov.au/copyright) specifies
CC BY 4.0 for covered material, excluding images, branding and third-party
content. Third-party material may need permission. See the [disclaimer](https://www.vic.gov.au/disclaimer)
and [source notes](references/source-notes.md).
