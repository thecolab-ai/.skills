---
name: au-daleys
description: "Check Daleys Fruit Tree Nursery in Australia for pot sizes, plant heights, propagation, prices and availability by product link. No freight quotes or delivery eligibility."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Daleys Fruit Tree Nursery"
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
  thecolab.source_url: "https://www.daleysfruit.com.au/"
  thecolab.allowed_domains: "www.daleysfruit.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Daleys Fruit Tree Nursery

Use the exact /buy/ link or its filename from a [Daleys](https://www.daleysfruit.com.au/)
plant page. Case matters. This site can refuse cloud servers. Run from a
home connection if blocked.

```bash
python3 skills/au-daleys/scripts/cli.py avocado-hass-tree-grafted.htm
python3 skills/au-daleys/scripts/cli.py banana-ducasse-fruit-tree-musa-acuminata-balbisiana.htm --json
python3 skills/au-daleys/scripts/cli.py https://www.daleysfruit.com.au/buy/blueberry-biloxi-tree.htm
```

Quote pot volume, listed plant height, propagation, SKU, AUD price and
availability together. Each offer's `height` is the supplied plant size.
Quote `meta.max_height_in_ground` separately as the nursery's maximum
under good conditions when listed. Preserve specials such as minimum quantities.
Repeated offers for one SKU can share stock. Never add their counts.
Report any nursery quarantine text as listed. Missing fields are unknown.
A blank pot volume is null in JSON. Do not infer the size from other offers.
No eligibility check, shipping quote, guarantee of stock or purchase.

JSON gives one result per verified offer in the plant table, including sold out
sizes. Preserve the lead time on Pre Order labels. A preorder does not
indicate available stock. In Stock and Sold Out are separate labels. No paging.
Report partial listings with skipped counts, SKUs and one-based offer
columns. An unverified or withdrawn column is omitted, including one missing a SKU. A discount requires
the displayed minimum and unit price to match the structured offer. Changed column
count or SKU order invalidates the table.
Meta includes total offers, source URL, retrieval time in UTC and null
latest_data because no listing timestamp is given. Offer validity dates
are calendar dates, checked for expiry using NSW local time (Sydney).
Exit 2 covers invalid links and HTTP 404, 4 blocked or limited access,
5 network failure and 6 changed, stale or inconsistent listings.

[Daleys terms](https://www.daleysfruit.com.au/disclaimer.htm) allow
reprinting non-copyright material with attribution and context preserved.
Marked copyright material remains protected. See [source notes](references/source-notes.md).

Daleys robots.txt excludes /search.php, so use direct plant pages only.
