---
name: au-tga-alerts
description: "Search Australia’s TGA feeds for recent medicine and medical device safety alerts, significant or consumer-level recalls, product alerts and corrections. Returns publication dates and official links. Excludes the full DRAC database, supply shortages and personalised advice."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "health"
  thecolab.source_owner: "Therapeutic Goods Administration"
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
  thecolab.source_url: "https://www.tga.gov.au/feeds/alert/market-actions.xml"
  thecolab.allowed_domains: "www.tga.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian TGA alerts

Use Python 3.10+ and network access from the skill folder.

```sh
python3 scripts/cli.py market sertraline --json
python3 scripts/cli.py safety finasteride
```

- `market` searches significant or consumer-level recalls, product alerts and
  product corrections. Keep the distinction between action types.
- `safety` searches separate safety warnings for medicines and devices.

Each command searches its own 50-item RSS feed only. The optional query is a
case-insensitive substring of the headline or summary. Omit it for recent
items. Use `--limit` (1–50, default 10) and `--json` on either command.
Report the feed, publication date, source link and any limitations.
The summary comes from the TGA. Refer to the notice for affected products,
batches and updates.

Coverage is always partial. An empty match says nothing about whether a
product is affected. The [full DRAC register](https://www.tga.gov.au/safety/recalls-and-other-market-actions/database-recalls-product-alerts-and-product-corrections-drac)
is outside this skill. No personal medical advice.

JSON metadata includes UTC retrieval time, oldest and latest publication
dates, counts before and after the output limit and `paging_complete=false`.
RSS dates retain Australian eastern offsets (+10:00 or +11:00). Midnight
does not establish the time an action began. A feed with a changed length
or newest entry over 120 days old fails. See [source notes](references/source-notes.md).

## Reuse

© Commonwealth of Australia. The [TGA copyright notice](https://www.tga.gov.au/about-us/using-our-website/copyright)
permits fair dealing including private study and research and reproduction
allowed under the Copyright Act 1968. Permitted reproductions must credit the
Commonwealth and include the original copyright and [disclaimer](https://www.tga.gov.au/about-us/using-our-website/disclaimer)
notices. Retransmission, distribution and commercialisation require prior
written approval. Do not use the site to sell products or services or drive
commercial traffic. Link to the original when reuse is unauthorised.

Use `scripts/test_contract.py` offline and `scripts/smoke_test.py` for one live lookup.
