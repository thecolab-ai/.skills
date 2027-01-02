---
name: wa-southern-ports
description: "Look up Southern Ports shipping schedules in Western Australia by vessel, status or port at Albany, Bunbury and Esperance. Includes ETA, ETD, berthing, cargo and recent departures. No live tracking, navigation or guaranteed berth times."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "wa"
  thecolab.category: "transport"
  thecolab.source_owner: "Southern Ports Authority"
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
  thecolab.source_url: "https://www.southernports.com.au/in-port/shipping-schedule"
  thecolab.allowed_domains: "www.southernports.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Southern Ports shipping schedule

Look up vessel calls at Albany, Bunbury and Esperance on the
[Southern Ports schedule](https://www.southernports.com.au/in-port/shipping-schedule).
Personal, non-commercial use only. Times may change. Unsuitable for
navigation, operational decisions or live tracking.

```bash
python3 skills/wa-southern-ports/scripts/cli.py --port albany --status due
python3 skills/wa-southern-ports/scripts/cli.py --port bunbury --json
python3 skills/wa-southern-ports/scripts/cli.py --status departed --page 2 --json
```

- Combine `--port` (albany, bunbury, esperance), `--status` (due, at-anchor,
  in-port, departed) or `--vessel` (case-insensitive name fragment).
  Omit filters for the complete published list. Follow `meta.next_page`
  with `--page N` until null for all matches, 25 calls at a time.
- Quote each call separately. One vessel can visit multiple ports or
  return to a port. Retain the source status, ETA, ETD, berthing time,
  berth and adjacent ports. Empty commodities and null fields mean unknown.
  Times are displayed as supplied, assumed local AWST (UTC+8) because
  the page gives no zone. Never infer status from a scheduled time.
- Report source URL and UTC retrieval time. The update time is unknown.
  `latest_data` is the latest ETD date among all calls marked Departed.
  Treat the schedule as a snapshot with no guaranteed coverage window.
- Invalid input or an unmatched filter on a populated schedule exits 2, access
  blocks 4, network errors 5 and incomplete or inconsistent schedules 6. A
  schedule with no vessels also exits 6, as nothing on the page confirms it.

## Rights

© Southern Ports, all rights reserved. [Terms of use](https://www.southernports.com.au/terms-of-use)
permit personal, non-commercial use subject to conditions. Retain copyright,
references and disclaimers. No modification of documents, repackaging, sale
or commercial provision to others. Check permission for other uses.
MIT covers the code. See [source notes](references/source-notes.md).
