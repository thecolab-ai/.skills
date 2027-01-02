---
name: coromandel-cathedral-cove-shuttle
description: "Look up Hahei’s Mautohe Cathedral Cove shuttle in the Coromandel, New Zealand. Use for return fares, child ages, seasonal timetable, holiday service, parking, stops and ticket conditions. No live operating status, track conditions or bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "waikato"
  thecolab.place: "thames-coromandel"
  thecolab.category: "transport"
  thecolab.source_owner: "Cathedral Cove Park & Ride"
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
  thecolab.source_url: "https://www.cathedralcoveparkandride.co.nz/home"
  thecolab.allowed_domains: "www.cathedralcoveparkandride.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Cathedral Cove Park & Ride

Read the [operator’s published timetable](https://www.cathedralcoveparkandride.co.nz/home)
from this folder.

    python3 scripts/cli.py
    python3 scripts/cli.py --json

Report the seasonal hours in Pacific/Auckland time with the NZD return fare,
age limit and ticket timing rule. Include the weather warning and distinguish
the estimated wait from a guaranteed frequency. The shuttle reaches the
lookout at the start of the walk. `meta.conditions.walk_estimate` is the
operator’s estimate each way on foot, or null if unclear. Neither shuttle operation nor track access
is confirmed for any particular day.

Use `meta.conditions` with the timetable rows. Give the source, UTC retrieval
time and page edit date. No fare validity period is published. Counts cover
one timetable. If partial, report skipped positions and leave those hours
unknown. Exit 2 means invalid input, 4 blocked or rate limited, 5 network
failure and 6 unverifiable data. Disclose warnings for edits over a year old.

Cathedral Cove Park & Ride publishes no open reuse licence on the linked
page. Check permission for redistribution or commercial use.
See [source notes](references/source-notes.md).

The general robots.txt rules allow both requested paths.
