---
name: nz-fringe-festival
description: "Search Wellington’s New Zealand Fringe Festival programme by venue, genre or show title. Look up performance times, rooms, durations and age restrictions from a public event link. No seat counts, prices, bookings or availability guarantees."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "wellington"
  thecolab.place: "wellington"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "New Zealand Fringe Festival"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://tickets.fringe.co.nz/events/"
  thecolab.allowed_domains: "tickets.fringe.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ Fringe Festival in Wellington

Run from the skill folder. Search a title, venue or genre by substring,
ignoring case and macrons. Pass a returned ID including its colon to
`--event` for the published calendar.

```bash
python3 scripts/cli.py --search "Thistle Hall"
python3 scripts/cli.py --event 446:10459 --json
python3 scripts/cli.py --event 446:10414
```

Include the source URL and UTC retrieval time. The
[programme index](https://tickets.fringe.co.nz/events/) is undated. Each
show counts once by ID. A missing genre is unknown. A venue match alone
cannot establish that a show is still running.

Report the full calendar dates and Wellington local times (Pacific/Auckland)
with the title and venue. The latest listed performance date is `latest_data`.
Keep any `CANCELLED` suffix prominent. The festival may retain sessions
for cancelled shows. `meta.cancelled_in_title` lists matching IDs when present.
Preserve the date label alongside the local session time for midnight shows.
An undated on-demand entry has no start time. Include room, duration,
age restriction and content warning where given. Report skipped IDs or
sessions and treat their details as unknown. Update times and availability
are unknown. This lookup
excludes checkout, prices, seat counts and any access requiring an account.
Preserve the coverage warning. A missing entry cannot establish cancellation.

NZ Fringe Festival retains copyright. Its [ticketing page](https://www.fringe.co.nz/festival-info/ticketing/)
links the [conditions of sale](https://drive.google.com/file/d/1NiRi0PZ6Vuo0QR8xUKisUaSOfAWxr2lf/view).
No open licence for listings is stated. Credit the festival and link to
the show. See `references/source-notes.md` for source details.
`scripts/provenance.py` supplies the JSON envelope. `scripts/test_contract.py`
runs offline and `scripts/smoke_test.py` includes live checks.
