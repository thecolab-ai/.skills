---
name: nz-99-bikes-workshop
description: "Check 99 Bikes New Zealand workshop prices, bike service package inclusions, e-bike add-ons and e-scooter repair rates. Shows NZD full, Club and With Service prices where published. No bookings or quotes."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "99 Bikes New Zealand"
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
  thecolab.source_url: "https://www.99bikes.co.nz/pages/repairs"
  thecolab.allowed_domains: "www.99bikes.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# 99 Bikes NZ workshop

Read the three tables on the [NZ repairs page](https://www.99bikes.co.nz/pages/repairs?country=NZ).
Search for all words in a section and service name. Hyphens and case are
ignored and `e-bike` matches `electric bike`. Omit the query for every row.

```bash
python3 scripts/cli.py --query Packages --json
python3 scripts/cli.py --query "e-bike firmware"
python3 scripts/cli.py --query "brake bleed" --json
python3 scripts/cli.py --query "scooter tyre"
```

- Give the section, full service label, NZD price tier, units and relevant
  conditions. Keep hourly and per-wheel qualifiers. A null is unlisted.
  “Not Included” is the table's minus mark. Neither means free.
- Search `Packages` to see the inclusion matrix in `features`. Queries
  exclude feature names. The shop limits eligible installations to
  in-store purchases. Club add-on prices require Standard or higher.
- All e-bikes require the add-on. At verification the banner and Add-ons
  table gave $39 Club while Electronic gave $40 Club. Cite the live
  `conditions` and `ebike_club_prices` separately. Leave the payable
  amount unknown if they disagree.
- Scooter rates exclude parts. The shop can decline repairs. This listing
  does not establish a booking, stock, a final charge or promotional terms.
- Cite the URL and UTC retrieval time. No rate date is published. Report
  `meta.skipped` for partial results, including any unreadable features.

The [terms of service](https://www.99bikes.co.nz/policies/terms-of-service)
apply to visitors and link to [terms of sale](https://www.99bikes.co.nz/pages/terms-of-sale)
that allow orders to be declined for website errors. No open licence found.
See [source notes](references/source-notes.md).

Robots.txt excludes certain sorted and filtered collection URLs but allows the workshop page.
