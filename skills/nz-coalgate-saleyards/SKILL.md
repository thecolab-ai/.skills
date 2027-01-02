---
name: nz-coalgate-saleyards
description: "Look up the latest Coalgate Saleyards sheep prices in Canterbury, New Zealand. Returns the published dollar ranges for large, medium and small prime lambs, prime ewes and store lambs. Excludes cattle, individual lots and live bids."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "canterbury"
  thecolab.place: "coalgate"
  thecolab.category: "farming"
  thecolab.source_owner: "Canterbury Central Sale Yards Ltd"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://www.coalgatesaleyards.co.nz/"
  thecolab.allowed_domains: "www.coalgatesaleyards.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Coalgate Saleyards sheep prices

Run from this directory. The CLI reads the featured Post Sales Report on [Coalgate Saleyards](https://www.coalgatesaleyards.co.nz/).

```bash
python3 scripts/cli.py
python3 scripts/cli.py --stock prime-ewes --json
python3 scripts/cli.py --stock store-lambs --size small
```

- Omit `--stock` for all published ranges or select `prime-lambs`, `prime-ewes` or `store-lambs`. Optionally select `--size large`, `medium` or `small` within one or all classes. Stock names also accept spaces and dashes. Keep class, size, low and high together. If a mixed prime lamb yarding includes hoggets, quote the full `heading`. The report gives one set of prices for that section.
- Preserve any published counts in `heading`. Where available, `meta.market_comments` gives the yard’s introductory comments by class. A comment describes the whole class even with a size filter.
- Quote the sale date in New Zealand local time (`meta.latest_data`), retrieval time in UTC and direct report link. The published ranges use dollar signs. NZD is assumed. The pricing basis and GST treatment are unknown. Do not assign a per-head or per-kg unit.
- These are the latest posted results for this yard. They exclude cattle, sale forecasts, individual lots and live bids. `meta.total` counts returned ranges across `before_filter` rows. The skill warns for reports older than four weeks. Report `meta.skipped_count` and `meta.skipped` for unreadable or repeated ranges. Ambiguous headings or no verifiable prices for a selection give an error. When the report explicitly says no store lambs were offered, `meta.not_offered` lists Store Lambs and a store-only query returns no prices.

The site states [© Copyright Canterbury Central Sale Yards Ltd](https://www.coalgatesaleyards.co.nz/). Its [policies](https://www.coalgatesaleyards.co.nz/policies.html) cover yard operations. No open licence for report reuse was found. Credit the yard and check permission before redistribution. See [source notes](references/source-notes.md) for parsing limits.

The saleyard’s robots.txt asks for three seconds between requests, including separate runs.
