---
name: wa-fuelwatch
description: "Look up Western Australian fuel prices for tomorrow, today or yesterday near a suburb or town in the official FuelWatch RSS feed. Use for posted petrol, diesel or LPG prices in cents per litre, including nearby suburbs. Limited feed, no live stock or statewide station list."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "wa"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "FuelWatch"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.fuelwatch.wa.gov.au/tools/rss"
  thecolab.allowed_domains: "www.fuelwatch.wa.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# WA FuelWatch

Use `scripts/cli.py` for one suburb, product and WA calendar day at a time.

```bash
python3 skills/wa-fuelwatch/scripts/cli.py Perth --day tomorrow --json
python3 skills/wa-fuelwatch/scripts/cli.py Broome --fuel diesel --day yesterday
python3 skills/wa-fuelwatch/scripts/cli.py "Mount Lawley" --exact --json
```

- Default day is today. [WA price rules](https://www.consumerprotection.wa.gov.au/fuelwatch-and-fuel-prices)
  set a 24-hour price period from **06:00 AWST** (UTC+8 year-round).
  Before 06:00, use yesterday for the period already in effect. Tomorrow's
  list is published after 14:30 AWST. Never substitute today's list.
- Choose `--fuel` from `ulp` (default), `premium` (Premium Unleaded), `98`
  (98 RON), `diesel`, `brand-diesel`, `lpg` or `e85`.
- Include surrounding suburbs unless `--exact` is set. Quote each station's
  actual suburb, restrictions, price in Australian cents per litre and date.
  `meta.latest_data` is the price date. Retrieval time is UTC.
- FuelWatch describes this as the ten cheapest prices but can send more. Return the entire
  single RSS response in source order. `feed_count` counts listings received.
  Coverage is partial, with no paging or area total. Stock, access and
  opening hours are unverified. An empty feed cannot distinguish an unknown
  place from missing product coverage and returns an error.

## Source and reuse

Credit [FuelWatch](https://www.fuelwatch.wa.gov.au/) with that link when
showing prices. The [RSS terms and parameter guide](https://www.fuelwatch.wa.gov.au/tools/rss)
permit free use on a webpage or app with attribution and a link back.
The feed retains copyright. The trimmed Broome sample is from FuelWatch.

Run `scripts/test_contract.py` for offline checks or `scripts/smoke_test.py`
for fixtures and one live check. Both use the CLI and its local
`scripts/provenance.py` helper.

See [source notes](references/source-notes.md) for date checks and errors.
