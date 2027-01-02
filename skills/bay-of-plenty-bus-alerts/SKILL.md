---
name: bay-of-plenty-bus-alerts
description: "Check published Baybus service alerts for New Zealand’s Bay of Plenty, including Tauranga and Rotorua. Find bus cancellations, delays, detours and stop changes by route number, with affected trips and dates. No live vehicle positions, timetable search or guarantee a bus is running."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "bay-of-plenty"
  thecolab.category: "transport"
  thecolab.source_owner: "Bay of Plenty Regional Council Toi Moana"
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
  thecolab.source_url: "https://www.baybus.co.nz/alerts"
  thecolab.allowed_domains: "www.baybus.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Bay of Plenty bus alerts

Read the [Baybus alerts](https://www.baybus.co.nz/alerts) snapshot from the skill folder.

```bash
python3 scripts/cli.py alerts --json
python3 scripts/cli.py alerts --route 20
python3 scripts/cli.py alerts --route-id 2401 --period upcoming --json
```

- Give the feed time and route name alongside any notice. `--route` takes the public bus number (including letters). A number can match multiple places. `meta.matched_routes` lists the names and IDs. Use `--route-id` for one.
- `--period open` (default) includes notices with active or upcoming periods **at feed time**. Use `active`, `upcoming` or `all` for other views. All includes expired records still published. This is not a historical archive.
- A match returns the whole notice. Check `informed_entity` in JSON for the route, stop IDs and specific trips affected. A single cancellation need not affect other trips. Keep dates and exceptions in the description.
- Periods and updates use Pacific/Auckland with UTC offsets. Raw trip starts use NZ service dates and local service times. Retrieval is UTC.
- Repeat staleness warnings. No match cannot confirm normal service. For scheduled times use `gtfs-nz`.

## Terms and checks

Attribute © Bay of Plenty Regional Council Toi Moana. Its [terms](https://www.boprc.govt.nz/terms-of-use) permit personal, informational and non-commercial use only. Reproduce accurately, acknowledge source and copyright, avoid misleading or derogatory use and make no warranties. Republishing on another site requires written permission. Third-party rights are excluded. The code licence does not cover the alerts.

[Source notes](references/source-notes.md) describe the two endpoints, filters and failures. `scripts/provenance.py` supplies JSON metadata. Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for the live probe.
