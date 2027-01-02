---
name: au-highgrove-bathrooms
description: "Find Highgrove Bathrooms Australia products by name or code. Look up displayed AUD prices, dimensions, inclusions and WELS labels for bathroom fittings. No local stock, installation or suitability advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Highgrove Bathrooms"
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
  thecolab.source_url: "https://www.highgrovebathrooms.com.au/"
  thecolab.allowed_domains: "www.highgrovebathrooms.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Highgrove Bathrooms Australia

Search for a product name or code, then use the returned handle for one listing.

```bash
python3 skills/au-highgrove-bathrooms/scripts/cli.py search basin --limit 3
python3 skills/au-highgrove-bathrooms/scripts/cli.py search OL112-CH --json
python3 skills/au-highgrove-bathrooms/scripts/cli.py product ollie-tall-basin-mixer-lead-free-chrome --json
python3 skills/au-highgrove-bathrooms/scripts/cli.py product jasper-wall-hung-vanity-1500mm-white-oak-timber-veneer-w-top
```

- Search returns up to five predictive suggestions by default (limit 1–10).
  No paging or catalogue total. No match leaves availability unknown.
- Quote the title, product code and AUD price together. A separate regular
  price is included only when the page marks a sale. No custom builds,
  checkout offers, stock by store or delivery costs.
- Preserve the specification table labels and units exactly. Dimensions
  sometimes omit units and axis order. Leave these unknown even when a
  separate size has units. Missing rows and blank values are unknown.
  WELS labels are the retailer's claims. No register or warranty checks.
- Both commands accept `--json`. Include the source URL and UTC retrieval
  time. There is no verified update date. Product `complete` covers the one
  displayed table and is false for blank cells.
- An empty suggestion list with nothing beside it exits 0. It does not show
  that the shop has no such product. Invalid input or an unknown
  handle exits 2, access blocks 4, network failures 5
  and unverifiable listings 6. Observe `retry_after` when supplied.

[Highgrove's terms](https://www.highgrovebathrooms.com.au/policies/terms-of-service)
state prices are in AUD including GST where applicable and may change
without notice. Dimensions may vary. Purchased goods are for personal,
non-commercial use only and cannot be resold. No open licence for the
site data identified. See [source notes](references/source-notes.md).
