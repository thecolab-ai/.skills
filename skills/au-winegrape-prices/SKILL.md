---
name: au-winegrape-prices
description: "Find Australian winegrape purchases by vintage, region, variety and price band, with reported tonnes, total purchase value and average AUD per tonne in each band. No spot prices, forecasts or vineyard-level records."
license: MIT
compatibility: "Requires Python 3.10+, Australia/Adelaide time zone data and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "farming"
  thecolab.source_owner: "Wine Australia"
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
  thecolab.source_url: "https://www.wineaustralia.com/insights/national-vintage-report"
  thecolab.allowed_domains: "www.wineaustralia.com"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian winegrape purchase prices

Use the [Wine Australia National Vintage Report](https://www.wineaustralia.com/insights/national-vintage-report)
to look up purchases in a region and variety by reported price band.

```bash
python3 scripts/cli.py "Adelaide Hills" Barbera
python3 scripts/cli.py "Barossa Valley" Shiraz --vintage 2025 --json
```

Omit the vintage to select the newest workbook year. Use the published
region and variety names, ignoring case, accents, quotes and dash styles.
A name such as Pinot Grigio can match Pinot Gris/Grigio. Always give the
full combined label. The source does not split those figures.

- Keep each band with its purchased tonnes, total purchase value in AUD
  and average AUD per tonne. The average applies only to purchases in that
  band. Avoid presenting a band as the whole variety or a current offer.
- Treat missing bands as unknown. Reported zeros are retained. For a band
  marked unreliable by Wine Australia, flag the row and treat its price
  and purchase value as unknown. The source lists no individual sellers.
- Include Wine Australia, the workbook link, requested vintage, latest
  workbook vintage, UTC retrieval time, matched and source counts, and
  any partial, historical or stale warnings. No publication time is given.
- Bad inputs or a miss in a complete workbook exit 2, missing time zone 3, blocked or throttled
  requests 4, network failures 5 and unverifiable data 6.
  A miss with skipped rows exits 6. If all exact bands were rejected,
  do not substitute a combined category.

© Wine Australia. The [copyright statement](https://www.wineaustralia.com/copyright)
permits personal non-commercial downloads and use subject to specific
notices. It restricts copying, changes and supplying material to others.
Retain copyright notices. Check permission for other uses. See the
[terms](https://www.wineaustralia.com/terms-of-use) and
[source notes](references/source-notes.md).
