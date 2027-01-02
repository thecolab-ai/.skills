---
name: au-couriersplease-depots
description: "Look up CouriersPlease depot and office addresses, working days and regular opening hours in Australia by state, name or suburb. Excludes collection points, parcel tracking, holiday hours and pickup eligibility."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "transport"
  thecolab.source_owner: "CouriersPlease"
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
  thecolab.pack: "au-commercial-web"
  thecolab.source_url: "https://www.couriersplease.com.au/help-centre/depot-locations"
  thecolab.allowed_domains: "www.couriersplease.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# CouriersPlease Australia depots

Read the [depot directory](https://www.couriersplease.com.au/help-centre/depot-locations).
An optional case-insensitive substring matches either the depot name
or the address. Combine with a state abbreviation or omit filters to
read every listing.

```bash
python3 skills/au-couriersplease-depots/scripts/cli.py --state NSW
python3 skills/au-couriersplease-depots/scripts/cli.py "Western Sydney" --json
```

- Give the full depot label, street address, days and hours as listed,
  record update time, detail link and UTC retrieval time. Distinguish
  customer offices from delivery warehouses. A listing does not establish
  public access, collection eligibility or service to an address.
- Assume depot local time, including daylight saving where applicable.
  The source specifies no zone for hours. Records can be years old.
  Current hours and holiday exceptions are unknown. Dots become null
  (unknown). Preserve split weekday schedules verbatim.
- `total` counts matches among `listed_rows` after checking one complete
  page. `latest_data` is the latest UTC record update among matches.
  Exit 2 for invalid input or no match, 4 blocked or rate limited, 5
  network failure, 6 changed or incomplete directory. A directory
  that lists no depots also exits 6, because the page has no notice to confirm it.

CouriersPlease claims copyright in the directory footer. Its linked
[Terms of Carriage](https://www.couriersplease.com.au/Media/Terms_and_Conditions_of_Carriage_e684b2c544.pdf)
concern freight. No open licence or commercial reuse grant found.
See [source notes](references/source-notes.md).

Robots.txt excludes /api/redirects, which this lookup does not use.
