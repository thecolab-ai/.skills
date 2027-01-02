---
name: au-timbecon
description: "Check Timbecon Australia woodworking tool prices, size or pack and displayed stock counts by exact SKU for Melbourne, Balcatta and Canning Vale. No reservations, delivery estimates or general product search."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "vic,wa"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Timbecon"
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
  thecolab.source_url: "https://www.timbecon.com.au/"
  thecolab.allowed_domains: "www.timbecon.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Timbecon tool stock

Use a [Timbecon](https://www.timbecon.com.au/) SKU including the size or
pack suffix. Copied typographic dashes are accepted.
The lookup checks only the first suggested product, then
requires an exact SKU match and reads its selected option. A failed
lookup cannot establish that the product is absent.

```bash
python3 skills/au-timbecon/scripts/cli.py N-813219 --json
python3 skills/au-timbecon/scripts/cli.py N-813225
python3 skills/au-timbecon/scripts/cli.py CPC-100-K-4
python3 skills/au-timbecon/scripts/cli.py RT-810-K1-SRM
```

Quote SKU, option, AUD price and each branch's quantity as printed.
Report skipped variants or branches by count and name. Missing stock is
unknown. A comparison amount is the crossed-out figure on the page
and does not establish a previous selling price.
Keep 10+ as a lower bound. Distinguish the online available flag from
the branch quantities. Stock can change. No pickup confirmation, freight
quotes, backorder dates or reservations.

JSON meta includes the variant URL, retrieval time in UTC, price and
availability, branch total and null data date. No stock or price timestamp
is published. Three branches on one page. Exit 2 covers SKU mismatch on a suggested product or
invalid input, 4 blocked or limited access, 5 network failure and 6
changed or inconsistent listings.

[Timbecon terms](https://www.timbecon.com.au/policies/terms-of-service)
say displayed prices include 10% Australian GST and advertised products
may need sourcing or backordering. No open licence stated. See
[source notes](references/source-notes.md).

A verified response listing no suggestions succeeds with empty results.
