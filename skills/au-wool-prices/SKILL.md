---
name: au-wool-prices
description: "Check Jemalong Wool's latest Australian auction report for AWEX micron prices, NRI and MCI, previous sale change, last year and one-year averages, bales offered and passed-in rate. No wool valuation, forecast or individual lots."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "farming"
  thecolab.source_owner: "Jemalong Wool"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "au-commercial-web"
  thecolab.source_url: "https://www.jemalongwool.com.au/"
  thecolab.allowed_domains: "www.jemalongwool.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian wool auction indicators

Read [Jemalong Wool's latest sale](https://www.jemalongwool.com.au/)
from the skill directory.

```sh
python3 scripts/cli.py
python3 scripts/cli.py --indicator 19 --json
python3 scripts/cli.py --indicator 21
```

- An intact sale summary and guide with no rows still give the sale details.
  Report prices as unknown. A missing guide or an error notice fails.
- Omit the filter for the published table. Use a micron grade
  (for example `19`, `19.0`, `19–micron` or `19µm`), NRI or MCI.
  Include `meta.skipped` and `meta.skipped_names` if any rows failed verification. This covers one broker's
  reported sale. Other selling centres and individual lots are outside
  scope.
- Include current price, signed change from the comparison sale,
  last sale, last year and one-year average. The table credits AWEX
  without printing a unit. State the [AWEX indicator convention](https://www.awex.com.au/MIR/)
  of Australian cents per clean kilogram. No greasy wool conversion,
  valuation or forecast.
- Null in a price column represents an explicit no-quote dash. A
  null change is unknown. A zero change means unchanged. Keep both
  dates, sale code, bales offered and passed-in percentage. Dates
  are source calendar dates. Freshness uses Australia/Sydney time.
  Include any age warning, source URL and UTC retrieval time.

© Jemalong Wool Pty Ltd. All rights reserved per the
[site footer](https://www.jemalongwool.com.au/). Credit Jemalong Wool
and AWEX. No open licence or commercial redistribution permission
identified. See [source notes](references/source-notes.md).
