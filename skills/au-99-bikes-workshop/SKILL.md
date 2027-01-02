---
name: au-99-bikes-workshop
description: "Check bike service packages, individual repair and e-scooter workshop prices at 99 Bikes Australia. Returns full, Club, With Service and package-specific add-on labels. No quotes, bookings or repair advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "99 Bikes"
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
  thecolab.source_url: "https://99bikes.com.au/pages/workshop"
  thecolab.allowed_domains: "99bikes.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# 99 Bikes workshop rates in Australia

Search the [workshop page](https://99bikes.com.au/pages/workshop) by part
of a repair name or repair group, ignoring case. For a published base
price, use the exact package name (Kids, Tune-Up, Basic, Standard, Premium
or Ultimate). No quotes, calculated totals,
repair recommendations, appointment availability or bookings.

```bash
python3 scripts/cli.py "hub overhaul" --json
python3 scripts/cli.py "brake bleed"
python3 scripts/cli.py "e-scooters"
python3 scripts/cli.py "linkage" --json
python3 scripts/cli.py "e-scooter tyre"
python3 scripts/cli.py Premium --json
```

- Quote the full service label, including exclusions. Prices are AUD including
  GST. Keep “From” and “EA” (each). Parts and surcharges may be extra.
  Search matches exclusions too. A tyre install that excludes electric
  bikes can appear in an e-bike search.
- All Service Options shows Full Price, Club Price and With Service. The
  caret marks standard installations eligible for inclusion. E-scooter
  repairs are limited to brands available at 99 Bikes.
- Service Add–ons lists Club prices and inclusion labels by package. Keep
  these separate from With Service, even for identical repair names. For
  example, the two hub overhaul listings can differ. Preserve “Included”
  and “Not Included” as published. Neither states a standalone zero price.
- Service Packages gives the advertised Full and Club prices. Do not
  add repair or add-on prices. `meta.total` counts the six packages for
  these searches and both tables’ repair and add-on rows otherwise.
- Report `skipped_count` and the names in `skipped` for partial results.
  A miss with unreadable rows exits 6. The single page
  has no stated update date. Include the source URL and UTC retrieval time.
  Local store pricing and individual eligibility are unknown.
- Exit 2 for invalid or unmatched queries, 4 for blocks or rate limits,
  5 for unavailable service and 6 for unverifiable or changed schedules.

The [terms of service](https://99bikes.com.au/policies/terms-of-service)
cover online orders. No open licence or commercial reuse grant identified.
See [source notes](references/source-notes.md).
