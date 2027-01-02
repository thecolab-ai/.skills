---
name: au-battery-world
description: "Check a Battery World Australia branch for address, regular and holiday trading hours, conflicting hours, recycling, testing and fitting listings with conditions. No opening guarantees or service bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Battery World Australia"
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
  thecolab.source_url: "https://www.batteryworld.com.au/"
  thecolab.allowed_domains: "www.batteryworld.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Battery World Australia branch lookup

Use an Australian [branch](https://www.batteryworld.com.au/stores) link
or the slug following /stores/battery-world-. One store per request, no
pagination, postcode search, prices, stock, call-outs or bookings.

```bash
python3 skills/au-battery-world/scripts/cli.py auburn --json
python3 skills/au-battery-world/scripts/cli.py darwin
python3 skills/au-battery-world/scripts/cli.py belconnen
```

All times use the branch local clock. Each result gives the displayed
weekday hours and any hours in the page metadata. If they conflict, keep
both and flag the disagreement. An unlisted metadata day means unknown.
Holiday dates are day/month without a year. They can be stale or incomplete.
Never infer current opening, even if a service is advertised as 24-hour.

JSON meta includes the source URL, UTC retrieval time, address, counts,
conflict days, extra notes, holiday rows if published, services and conditions.
No source update timestamp. Keep the conditions with service labels.
Missing listings do not establish that a service is unavailable.
Exit 2 invalid input or 404, 4 blocked, 5 network failure, 6 unverifiable
branch, incomplete or changed page. An unknown slug can return a blank page.

[Battery World terms](https://www.batteryworld.com.au/terms-conditions)
include promotion conditions. The branch lists separate fitting and recycling
conditions. © Battery World Australia Pty Ltd. No open licence identified.
See [source notes](references/source-notes.md).
