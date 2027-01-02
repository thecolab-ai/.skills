---
name: au-terminal-gate-prices
description: "Read Australian wholesale terminal gate prices (TGP) for unleaded petrol and diesel in seven capital cities from AIP. Use for the latest published day or the five listed dates, in Australian cents per litre including GST. Excludes retail pump prices and forecasts."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "Australian Institute of Petroleum"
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
  thecolab.source_url: "https://aip.com.au/pricing/terminal-gate-prices/"
  thecolab.allowed_domains: "aip.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian terminal gate prices

Use `scripts/cli.py` for AIP's average wholesale terminal gate prices.

```bash
python3 skills/au-terminal-gate-prices/scripts/cli.py
python3 skills/au-terminal-gate-prices/scripts/cli.py --city Sydney --history --json
```

By default, return the latest listed date for every city. Select Sydney,
Melbourne, Brisbane, Adelaide, Darwin, Perth or Hobart with `--city`.
Use `--history` for all five listed dates in chronological order.

Each row contains both ULP and diesel in Australian cents per litre,
GST inclusive. Quote the date with the city and fuel. Dates are as printed
without a time zone. `meta.latest_data` is the latest column date and
`retrieved_at` is UTC. The tables are usually updated on weekday mornings
and may lag. Only describe the prices as published for the returned dates.
Data older than seven calendar days triggers an error.

The [Australian Institute of Petroleum](https://aip.com.au/pricing/terminal-gate-prices/)
states all rights reserved. No open licence is stated. See
[the source notes](references/source-notes.md) for coverage and attribution.

Run `scripts/test_contract.py` for offline checks and `scripts/smoke_test.py`
for the fixture and one live request. `scripts/provenance.py` supplies the
result envelope.
