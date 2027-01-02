---
name: coromandel-transfer-stations
description: "Find Thames-Coromandel District refuse and recycling transfer station addresses and opening hours in Waikato, New Zealand. Check summer and holiday changes, last transaction, after-hours drop-off, payment methods and weighbridges by town. No live status or fee quotes."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "waikato"
  thecolab.place: "thames-coromandel"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "Thames-Coromandel District Council"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.tcdc.govt.nz/Our-Services/Rubbish-and-Recycling/Refuse-and-recycling-transfer-Stations-RTS/Hours-at-refuse-and-recycling-transfer-stations"
  thecolab.allowed_domains: "www.tcdc.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Coromandel transfer stations

Run without filters for every station. Use an exact town name including
“Town” for Coromandel Town. Case and macrons are optional.

```bash
python3 scripts/cli.py --station Pauanui
python3 scripts/cli.py --station Thames --json
```

Include the location introduction (`location_intro`) and full payment terms
(`payment`) for possible exceptions. Give the summer dates, holiday closures
and last transaction with the station's regular schedule. Quote the date on each
schedule. The February changeover is the effective date of regular hours.
Opening times are Pacific/Auckland. Publication dates, unscheduled closures
and live access are unknown. This lookup excludes prices and materials lists.

JSON has `results` and `meta` with three URLs, UTC retrieval, date basis,
district total, returned count, paging, skipped panels and partial flag.
The council explicitly groups stations with and without weighbridges.
A false `after_hours_listed` means unlisted, so access is unknown. Use
the after-hours conditions only for named sites. Bag fees are unspecified.

[Council terms](https://www.tcdc.govt.nz/Site-Footer/Sub-Footer-Links/Disclaimer/Terms-and-Conditions)
permit lawful personal non-commercial access, viewing and printing only.
No commercial exploitation. Modification, copying, reproduction or
republication requires written authorisation. Credit Thames-Coromandel
District Council and related rights holders. The council's robots.txt
disallows automated access to a differently capitalised transfer stations
path. Check that your use is allowed. See [source notes](references/source-notes.md).
