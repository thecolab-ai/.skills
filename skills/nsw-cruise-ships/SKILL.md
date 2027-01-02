---
name: nsw-cruise-ships
description: "Look up scheduled cruise ship arrivals, departures, berths and port call status at Sydney Harbour, Newcastle and Eden in New South Wales, Australia. Includes the Overseas Passenger Terminal and White Bay. Excludes freight, actual vessel positions and passenger bookings."
license: MIT
compatibility: "Requires Python 3.10+, Australia/Sydney timezone data and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "transport"
  thecolab.source_owner: "Port Authority of New South Wales"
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
  thecolab.source_url: "https://www.portauthoritynsw.com.au/cruise/sydney-harbour/sydney-harbour-cruise-schedule"
  thecolab.allowed_domains: "www.portauthoritynsw.com.au,webservices.portauthoritynsw.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW cruise ship schedules

Use `scripts/cli.py` to fetch one port's full public Excel export. Select
[sydney](https://www.portauthoritynsw.com.au/cruise/sydney-harbour/sydney-harbour-cruise-schedule),
[newcastle](https://www.portauthoritynsw.com.au/newcastle-harbour-cruise-schedule)
or [eden](https://www.portauthoritynsw.com.au/cruise/port-eden/eden-cruise-schedule).

```bash
python3 skills/nsw-cruise-ships/scripts/cli.py --port sydney --limit 3
python3 skills/nsw-cruise-ships/scripts/cli.py --port newcastle --json
python3 skills/nsw-cruise-ships/scripts/cli.py --port eden --month 2027-01 --json
```

- Optionally filter by `--month YYYY-MM` (local arrival) or `--ship`
  (full vessel name, case insensitive). The default is the first 10 entries
  in scheduled arrival order, including any earlier calls still in the file.
- Treat times as local Australia/Sydney with AEST or AEDT offsets. These
  are planned calls subject to change. Even a Confirmed call does not
  establish actual movements or passenger booking status.
- JSON `meta.latest_data` is the workbook creation timestamp. The last
  schedule revision time is unknown. Retrieval is UTC. `paging_complete`
  covers the single export. If `truncated` is true, report `returned` of
  `total` matches and increase `--limit` to that total for all matches.
- No matching entry means unknown. Invalid or unmatched requests exit 2,
  missing timezone data 3, blocks 4, network failures 5 and invalid or
  expired schedules 6.

The Port Authority's [terms](https://www.portauthoritynsw.com.au/terms-use)
and [copyright notice](https://www.portauthoritynsw.com.au/legal/copyright-and-disclaimer)
restrict copying, adaptation, storage, publication, transmission and
commercialisation without prior written permission, subject to authorised
uses and legal exceptions. Use only as permitted. No schedule data is bundled.

See [source notes](references/source-notes.md) for parsing and tests.
