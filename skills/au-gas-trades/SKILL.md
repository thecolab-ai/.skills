---
name: au-gas-trades
description: "Read Australian Gas Supply Hub daily transaction summaries by product location. Shows reported volumes, trades, delivery dates and prices. No offers, benchmarks or retail rates."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld,sa"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "Australian Energy Market Operator (AEMO)"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://nemweb.com.au/Reports/Current/GSH/GSH_Daily_Trans_Summary/"
  thecolab.allowed_domains: "nemweb.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Gas Supply Hub trades

Read the latest [daily transaction summary](https://nemweb.com.au/Reports/Current/GSH/GSH_Daily_Trans_Summary/)
using Python 3. Optionally select an exact product location from the report,
ignoring case. Available locations vary.

```bash
python3 skills/au-gas-trades/scripts/cli.py
python3 skills/au-gas-trades/scripts/cli.py --location WAL --json
```

- Report location, exact product label, delivery gas dates, trade count,
  quantity in GJ and open, high, low, close and volume-weighted average
  price (VWAP) in AUD/GJ. Preserve NNt and other product qualifiers.
- Keep the report date separate from the delivery date range. Issue and
  last change times use AEST (UTC+10). Cite the source URL and UTC
  retrieval time. No individual execution timestamps.
- Delivery ranges can overlap. Keep quantities as published without
  adding across rows or multiplying by days. Absence of a location
  does not establish zero volume. No live quotes, benchmark prices or
  confirmation of delivery. [Coverage and freshness](references/source-notes.md).

[AEMO copyright permissions](https://www.aemo.com.au/privacy-and-legal-notices/copyright-permissions)
allow use for any purpose with accurate attribution of AEMO and its material.
Confidential and third-party-owned commissioned reports are excluded.
Credit Australian Energy Market Operator, GSH Daily Transaction Summary,
including the fixture of three entries from 23 December 2026.
