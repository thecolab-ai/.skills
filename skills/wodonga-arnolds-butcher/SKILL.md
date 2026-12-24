---
name: wodonga-arnolds-butcher
description: "Check The Butcher at Arnold’s weekly meat specials in Wodonga, Victoria, Australia, including online and in-store dates, bulk carton prices and whole cuts per kilogram. No ordering or stock information."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "shopping"
  thecolab.source_owner: "The Butcher at Arnold’s"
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
  thecolab.source_url: "https://thebutcheratarnolds.com.au/index.php/this-weeks-prices/"
  thecolab.allowed_domains: "thebutcheratarnolds.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---


# Wodonga meat prices

Read [this week’s prices](https://thebutcheratarnolds.com.au/index.php/this-weeks-prices/) for The Butcher at Arnold’s, 6 Osburn Street, Wodonga VIC. Run in this directory.

```sh
python3 scripts/cli.py "pork leg" --json
python3 scripts/cli.py --section bulk
python3 scripts/cli.py brisket --section cuts --json
```

Omit the search to list all items. All words must occur in the group, product or size details, ignoring case. Optional sections are `specials`, `bulk` and `cuts`. The same cut may appear in multiple sections. Report each with its own `meta.periods` entry. Counts refer to lines on the single weekly page.

- For specials, give the online and in-store dates separately. Preserve the price basis from `per`.
- Bulk prices cover a whole carton. Whole cuts show AUD per kilogram. Include average weights or pack details as printed. No final weights, checkout totals or availability.
- Dates are local to Victoria (AEST/AEDT), retrieval UTC. For bulk and cuts only a week start is printed. Outside that week or outside a special’s dates, quote the dated listing only and say current prices are unknown.

No match or invalid filter exits 2, access blocked 4, network error 5 and changed layout 6.

© The Butcher at Arnold’s. Its [terms](https://thebutcheratarnolds.com.au/index.php/terms-conditions/) cover a competition, including automated entries. No open licence or commercial reuse grant for prices was found. Attribute the retailer and link to the page. See [source notes](references/source-notes.md).
