---
name: au-water-partners-trades
description: "Look up Water Partners’ published permanent water trades in Australia by zone this season or last. Returns trade dates, from and to areas, volumes and displayed water share and allocation prices per ML. Excludes offers, temporary markets and trading actions."
license: MIT
compatibility: "Requires Python 3.10+, Australia/Melbourne timezone data and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "farming"
  thecolab.source_owner: "Water Partners"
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
  thecolab.source_url: "https://traderoom.waterpartners.org.au/permanenttrade/previoushistory?Adjustment=0"
  thecolab.allowed_domains: "traderoom.waterpartners.org.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Water Partners permanent trades

Read the [permanent trade history](https://traderoom.waterpartners.org.au/permanenttrade/previoushistory?Adjustment=0)
from the skill folder.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --season previous --zone 3
python3 scripts/cli.py --season previous --json
```

The default is the current July–June season in Australia/Melbourne.
Use `--zone` with the exact zone code at either end of the trade. A search
for 6 excludes 6B. A code matching no trade in a fully read report exits 2, or 6 when rows could not be read.
A report with no trades exits 6, because the source never says that a season has none.

Quote the trade date, full origin and destination, water share and
allocation volumes (ML) and their separate published prices (AUD/ML).
The history table does not identify product or reliability class. Keep
district suffixes. Do not infer the product, compare unlike rights, or
present a historical trade as an offer or a market-wide price.

Report the season and whether the result is partial. Totals cover the whole
season before filtering. The displayed rows can differ from the published
totals. Quote the published totals and flag discrepancies. Include the
source link and UTC retrieval time. See [source notes](references/source-notes.md).

[Water Partners](https://www.waterpartners.org.au/) states © Water Partners,
all rights reserved. No open reuse licence found. Check permission for
reuse, including commercial use. [robots.txt](https://traderoom.waterpartners.org.au/robots.txt)
disallows automated access to this path for named crawlers including GPTBot
and ClaudeBot. Check that your use is allowed. Its general content signals
are `search=yes,ai-train=no,use=reference`. Use for reference with attribution
only. Never log in, accept offers or place trades.
