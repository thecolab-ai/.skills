---
name: nz-beds4u
description: "Check Beds4U New Zealand mattress prices by size and compare mattress only with mattress and base bundles. Returns NZD listing prices, comparison prices and online availability, without branch stock or delivery quotes."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Beds4U"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://beds4u.co.nz/"
  thecolab.allowed_domains: "beds4u.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Beds4U New Zealand

Check [Beds4U](https://beds4u.co.nz/) prices from this skill directory.

```bash
python3 scripts/cli.py suggest mattress
python3 scripts/cli.py variants lomax-pillowtop-mattress --size Queen
python3 scripts/cli.py variants lomax-econ --json
```

- Suggestions are up to ten related products. There is no total or
  next page. Select the handle matching the model.
- Omit `--size` to see every option. The filter matches the full Size
  value, ignoring case. King, King Single and Super King are distinct.
  The total covers the full product before filtering.
- Report all option names and values together. Keep Mattress Only and
  Mattress & Base separate. Include the current price, availability
  and exact link for each. The seller's optional comparison price
  does not establish a previous selling price.
- Prices are NZD including GST unless stated otherwise. The online
  listing flag cannot confirm branch stock, quantities or delivery.
  Include UTC retrieval time. Product latest_data is null because the feed
  timestamp can change on each request. The age of individual
  prices and availability is unknown. This skill marks feeds over 30
  days old partial and stale. Report those as historical listings only.
  Timestamps over five minutes ahead of retrieval are rejected. These
  are local checks. The store gives no update schedule.
- Identify any skipped records when partial. A search with no suggestions
  succeeds with no results. Invalid input, an unknown handle or an unmatched `--size`
  exits 2, access limits 4, connection failures 5 and unverifiable feeds 6.

The [terms](https://beds4u.co.nz/policies/terms-of-service) require written
permission to copy website content. No open licence identified. Limit
answers to the requested facts and links. MIT covers the code only.
See [source notes](references/source-notes.md).
