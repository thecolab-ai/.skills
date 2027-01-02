---
name: dunedin-parking
description: "Check Dunedin City Council parking building and off-street car park locations, opening hours, maximum stays, payment methods and weekday or weekend fees in New Zealand. No on-street meters, live occupancy, charges calculation or booking."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "otago"
  thecolab.place: "dunedin"
  thecolab.category: "transport"
  thecolab.source_owner: "Dunedin City Council"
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
  thecolab.source_url: "https://www.dunedin.govt.nz/services/parking/where-you-can-park/off-street-car-parking-options"
  thecolab.allowed_domains: "www.dunedin.govt.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Dunedin Parking

From this folder, select covered buildings or off-street surface lots.

```sh
python3 scripts/cli.py buildings --json
python3 scripts/cli.py lots
```

Include the Dunedin City Council URL, page update date, fee year, retrieval
time (UTC), local hours (Pacific/Auckland) and holiday and long-stay notes.
Preserve the payment notes and the library exception. Keep Pay By Plate
and app payment restrictions distinct. Report `skipped_count` and identify
any skipped rows by table and name or position.
Fees are NZD including GST. Keep the labels and time bands as printed. Report
a billing interval only where stated. Blank weekend cells for Wall Street
are unknown. Only an explicit “Free” establishes a free rate in a cell.

Hours and fees are separate tables. Names and coverage can differ (including
Fredrick and Frederick Street). Never join by row position or infer a fee for
an unlisted building. The page has both general and short-term public holiday
wording. Quote both where relevant. Current vacancies, on-street rules and
price calculations are outside this lookup. If the site refuses a cloud
connection, try a home connection.

[Dunedin City Council terms](https://www.dunedin.govt.nz/about-this-site)
say information may be used free upon request with source acknowledgement.
Request permission before reuse. Identify council links clearly and do not
frame the pages. Third-party material belongs to its providers. Accuracy is
not warranted. See [source notes](references/source-notes.md).

Dunedin City Council’s robots.txt excludes query strings and internal paths, which this lookup avoids.
