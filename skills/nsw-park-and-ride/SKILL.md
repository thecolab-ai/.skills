---
name: nsw-park-and-ride
description: "Check NSW Transport Park&Ride car park spaces, reported occupancy and local update times by station or suburb in Australia for personal trip planning only. No bookings or guaranteed availability."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "transport"
  thecolab.source_owner: "Transport for NSW"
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
  thecolab.source_url: "https://transportnsw.info/travel-info/ways-to-get-around/drive/parking/transport-parkride-car-parks"
  thecolab.allowed_domains: "transportnsw.info"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW Transport Park&Ride availability

Use for personal trip planning only.
[Transport for NSW website terms](https://transportnsw.info/about-us/terms-conditions-of-using-this-site)
limit use to personal trip planning, uses permitted by law or separate
written agreement. TfNSW retains copyright, prohibits commercial use
and does not license this site under Creative Commons.

Run from the skill folder with Python 3.10+, network access and system
time zone data. No login or booking. Read the
[public Park&Ride page](https://transportnsw.info/travel-info/ways-to-get-around/drive/parking/transport-parkride-car-parks)
as a single snapshot. Fetch again for a new question.

```sh
python3 scripts/cli.py Tallawong
python3 scripts/cli.py --json
```

Search by a literal car park name or suburb fragment (2–100 characters,
case insensitive). Omit the query to read all listed locations. No match
exits 2. Report separate car parks individually, including their street,
local report time and spaces. A station can have several lots.

Capacity and occupancy are in spaces. Available spaces follow the page's
subtraction of occupancy from capacity. Use each reading's `reported_at`
in Australia/Sydney (AEST or AEDT), never another location's time or the
UTC retrieval time. `latest_data` is the newest non-future matched timestamp
when known. The skill withholds availability and occupied counts for
readings older than 15 minutes, future or uncertain times and inconsistent
counts. This cutoff is a skill precaution. Say unknown for null values and
include partial warnings and skipped entries. Availability can change
before arrival. See [source notes](references/source-notes.md).
