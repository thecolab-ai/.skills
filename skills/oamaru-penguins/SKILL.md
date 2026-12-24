---
name: oamaru-penguins
description: "Look up New Zealand’s Ōamaru Penguins evening viewing start time, latest penguin count, General and Premium ticket prices and entry conditions. Excludes daytime entry, future arrivals and availability."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "travel"
  thecolab.source_owner: "Ōamaru Penguins"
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
  thecolab.source_url: "https://www.penguins.co.nz/visit/evening-viewing/"
  thecolab.allowed_domains: "www.penguins.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Ōamaru Penguins evening viewing

Use for the little blue penguin colony in Ōamaru, New Zealand.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py
```

Return [evening viewing](https://www.penguins.co.nz/visit/evening-viewing/)
ticket categories with the full passenger or family labels, NZD including GST,
entry conditions and the UTC retrieval time. Ticket terms and prices are undated.
The free row requires an explicit under-five statement.

Quote the [Latest Stats](https://www.penguins.co.nz/) update with any local
start time (Pacific/Auckland) or count ashore. Keep “last night” relative to
the site's update. The site gives neither figure a calendar date. Wildlife
arrivals vary. Do not assign the figures to tonight or a future visit.
Keep partial warnings. Skipped values are unknown.

The [ticket terms](https://www.penguins.co.nz/about/terms-and-conditions/)
require dated entry and child supervision and prohibit evening photography
and filming. No open licence or commercial reuse grant found. Public read-only
lookup only. No bookings, payments, daytime tours or availability.

See [source notes](references/source-notes.md) and `scripts/provenance.py`.
Use `scripts/test_contract.py` offline and `scripts/smoke_test.py` for a live check.
