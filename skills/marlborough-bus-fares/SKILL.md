---
name: marlborough-bus-fares
description: "Look up New Zealand public bus cash fares in Blenheim, Spring Creek and Picton by Marlborough route, including concessions, bike rack rules and council conditions. No live departures, trip planning or bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "marlborough"
  thecolab.category: "transport"
  thecolab.source_owner: "Marlborough District Council"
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
  thecolab.source_url: "https://www.marlborough.govt.nz/services/bus-services/bus-routes-in-marlborough"
  thecolab.allowed_domains: "www.marlborough.govt.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Marlborough public bus fares

From the skill folder, select Blenheim north (1), south (2) or Picton–Blenheim
via Spring Creek (3). Numbers, route names and individual names such
as Witherlea or Spring Creek select a whole route. Blenheim alone is
ambiguous. Names ignore case, accents, quotes and dash styles.
This site refuses some cloud servers. Run it from
a home connection. Each command pauses seven seconds between pages. Leave
at least seven seconds between commands too.

```sh
python3 scripts/cli.py 1 --json
python3 scripts/cli.py 2
python3 scripts/cli.py 3 --json
python3 scripts/cli.py "Spring Creek" --json
```

Return the [route page](https://www.marlborough.govt.nz/services/bus-services/bus-routes-in-marlborough)
cash fares in NZD with the exact concession group and both sets of conditions.
Keep the [general conditions](https://www.marlborough.govt.nz/services/bus-services/about-our-bus-services)
with every answer. They qualify the routes' free SuperGold wording with a
time window and state the public holiday exception. Route 3 includes
published service hours and hail-and-ride notes. Routes 1 and 2 have no
hours in this lookup. Use Pacific/Auckland time. No PDFs or live service updates.

Use `meta.bike_rack_rules` for charges and capacity when published.
If `meta.partial`, give `skipped_count` and name the `skipped` journeys.
Their prices remain unknown.

JSON includes the full fare row count for that route, both URLs and UTC
retrieval time. The pages are undated (`latest_data` is null). Current fares
and actual operation are unknown. Missing or changed sections, extra pages,
unknown routes and blocked requests produce errors.

© Marlborough District Council. The [terms](https://www.marlborough.govt.nz/terms-and-conditions-of-use)
permit reproduction for website tasks or personal non-commercial use.
Acknowledge copyright and reproduce accurately without misleading.
Third-party material requires separate permission.
See [source notes](references/source-notes.md).
