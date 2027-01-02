---
name: nz-vineyard-area
description: "Look up New Zealand Winegrowers' latest national vineyard snapshot by region. Returns predicted planted and producing hectares, national shares, vineyard count, national variety mix, snapshot year and register year. No harvest tonnage, yields or winery listings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "farming"
  thecolab.source_owner: "New Zealand Winegrowers"
  thecolab.source_type: "community"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.nzwine.com/en/media/statistics-reports/vineyard-snapshots/"
  thecolab.allowed_domains: "www.nzwine.com"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# New Zealand vineyard area

Use [New Zealand Winegrowers’ national snapshot](https://www.nzwine.com/en/media/statistics-reports/vineyard-snapshots/) to find regional area planted in wine grapes and the area expected to produce. The latest snapshot gives predictions based on the previous year's member register.

```bash
python3 scripts/cli.py --region Marlborough
python3 scripts/cli.py --region "Hawke's Bay" --json
python3 scripts/cli.py --region Waikato --json
```

Omit `--region` for all regions. The filter matches a substring, ignoring case, accents, quote style, dash style and spaces around the slash. Keep combined regions such as Waikato/Bay of Plenty together.

- Give both the prediction year (`meta.latest_data`) and register year, the PDF link and UTC retrieval time. Use `meta.listing_date` as the date shown beside the linked snapshot. Original publication date is unknown. These are predicted hectares, with no harvest or yield measurements.
- Preserve planted and producing areas separately with each printed share of its national total. Keep less-than signs. Do not turn a share into a percentage of the region that is producing.
- Give both national figures and regional sums when they differ, for planted and producing hectares. If a region was skipped, the sums are null. Report any `meta.skipped_count` and `meta.skipped` names.
- Cite `meta.listing_url` for national producing hectares and the listing date. The PDF also provides `vineyard_count`, `average_planted_ha` and `varieties` in `meta`. Each variety share is within its national colour group. Report any skipped varieties in that group. See [source notes](references/source-notes.md).

© NZ Wine. The [legal disclaimer](https://www.nzwine.com/en/legal-disclaimer/) disclaims responsibility for accuracy, currency, completeness and relevance. No open licence was identified. Check permission for reuse. [robots.txt](https://www.nzwine.com/robots.txt) does not disallow the snapshot path.
