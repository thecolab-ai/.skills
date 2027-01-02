---
name: christchurch-world-buskers
description: "Search the 21–31 January 2027 World Buskers Festival timetable in Christchurch, New Zealand by date, show or venue. Find published performance times and pitch links. No ticket availability, booking or live confirmation."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "canterbury"
  thecolab.place: "christchurch"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "World Buskers Festival"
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
  thecolab.source_url: "https://www.worldbuskersfestival.co.nz/timetable/"
  thecolab.allowed_domains: "www.worldbuskersfestival.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# World Buskers Festival in Christchurch

Read one [festival day](https://www.worldbuskersfestival.co.nz/timetable/)
from 21 to 31 January 2027 inclusive. Run from the skill folder. Search by
part of a show name or venue, ignoring case and macrons. Combine filters
or omit them for every performance on the day.

```bash
python3 scripts/cli.py 2027-01-21
python3 scripts/cli.py 2027-01-22 --show Flamin --json
python3 scripts/cli.py 2027-01-23 --venue Portside
```

Include the date, local start, show and venue links, timetable URL and
UTC retrieval time. Starts are Christchurch local time (Pacific/Auckland,
NZDT UTC+13 for these dates). Each performance counts separately.
`latest_data` is the festival day. The page has no verified update time.
Report `past_day` and the coverage warning. `show_type` gives the guide's
Ticketed or Busker/Free category when verified, otherwise null. Do not infer price, ticket
requirements, availability or that a show went ahead. A filter miss on a populated day or
an out-of-range date exits 2. Report any `skipped_count` and `skipped` names.
The day total includes skipped rows. A miss on an incomplete day exits 6.

Personal, non-commercial use only. The [terms](https://www.worldbuskersfestival.co.nz/terms-conditions/)
allow viewing, downloading or printing for that purpose with copyright
and ownership notices intact. Keep the festival credit and ©2026
ChristchurchNZ notice. See [source notes](references/source-notes.md).

JSON uses `scripts/provenance.py`. Run `scripts/test_contract.py` offline and
`scripts/smoke_test.py` for fixture and live checks.
