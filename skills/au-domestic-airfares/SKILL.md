---
name: au-domestic-airfares
description: "Look up the cheapest return airfare in Australian dollars that BITRE recorded for a domestic city pair in a survey month since January 2010. Historical best discount fares only, excluding baggage surcharges, national indexes and bookable prices."
license: MIT
compatibility: "Requires Python 3.10+ and network access and Australian time zone data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "transport"
  thecolab.source_owner: "Bureau of Infrastructure and Transport Research Economics"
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
  thecolab.source_url: "https://www.bitre.gov.au/resource/aviation/domestic-airfares"
  thecolab.allowed_domains: "www.bitre.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian domestic airfare survey

Use [BITRE domestic airfares](https://www.bitre.gov.au/resource/aviation/domestic-airfares)
for historical monthly observations on selected routes.

```bash
python3 skills/au-domestic-airfares/scripts/cli.py --month 2026-12 --city Sydney --other-city Melbourne
python3 skills/au-domestic-airfares/scripts/cli.py --month 2025-12 --city Darwin --json
```

- Supply a survey month from 2010-01 through the CSV month and one
  or two exact city names. Match either order, ignoring case. Preserve
  the published route order without inferring the origin of travel.
- Quote `return_fare_aud` as a **surveyed return price** in nominal AUD,
  including taxes and carrier charges, excluding baggage surcharges.
  The CSV's $Value is preserved as a decimal string. No CPI adjustment.
- [BITRE's method](https://www.bitre.gov.au/airfares-collection-methodology)
  checks fares three weeks ahead for travel on the month's last Thursday
  and a return two weeks later. Holidays and subsidised tickets can affect
  results. No current quote, average paid price or confirmation of service.
- Give the source link, release date, last CSV month (`latest_data`),
  requested month and UTC retrieval time. Survey months are calendar
  labels. Return all matches from one file. Report `month_routes`
  separately from `total` matches. Coverage varies and can be partial.
- Unknown city, missing pair or invalid month exits 2, missing zone
  data 3, blocked or limited 4, network error 5 and changed file 6.

© Commonwealth of Australia. [Department copyright terms](https://www.infrastructure.gov.au/utilities/copyright.aspx)
require attribution. CC BY 4.0 applies where marked. No such mark
verified for this CSV. Check reuse rights before redistribution.
See [source notes](references/source-notes.md).
