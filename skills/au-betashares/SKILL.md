---
name: au-betashares
description: "Look up Australian Betashares ETF performance over 3 months and 1, 3, 5 and 10 years by fund code, with listed management cost. Personal reference only. No market prices, recommendations or forecasts."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Betashares"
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
  thecolab.source_url: "https://www.betashares.com.au/fund/"
  thecolab.allowed_domains: "www.betashares.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Betashares fund performance and costs

For Australian residents' personal reference only. Use Python 3.10+ and
Sydney time zone data from the repository root. Read the
[terms and conditions](https://www.betashares.com.au/terms-conditions/)
before use. The provider reserves rights, permits hard copies for personal
use and restricts reproduction and redistribution except as allowed by law.
No commercial use or republication.

```bash
python3 skills/au-betashares/scripts/cli.py A200
python3 skills/au-betashares/scripts/cli.py 28BB --json
```

- Use one exact, case-insensitive code from [All funds](https://www.betashares.com.au/fund/).
  The full table count includes entries without a code, excluded from
  matching. Category views repeat funds and are ignored.
- Quote the performance date, UTC retrieval time, source URL and basis.
  Returns are percentages based on AUD net asset values with distributions
  reinvested and fund expenses deducted. They exclude brokerage, bid-ask
  spreads and investor tax. Periods over one year are annualised. A dash
  becomes null (unknown). Past performance does not predict future returns.
- Management costs are annual percentages with no separate effective date.
  Include the cost note on the gross versus net asset basis and possible
  additional costs. Never present these figures as prices or forecasts.
- Unknown codes exit 2, missing time zone 3, blocks or rate limits 4, network
  failures 5 and changed tables 6. A table that states zero funds
  also exits 6, because it cannot be confirmed. Report the age warning for returns over 62 days old. See [source notes](references/source-notes.md).
