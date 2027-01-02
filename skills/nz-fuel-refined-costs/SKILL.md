---
name: nz-fuel-refined-costs
description: "What it cost to land petrol and diesel in NZ on a given day, beside the average pump price that day, from the Commerce Commission's fuel price monitoring: refined import cost estimate and national retail price in cents per litre for 91, 95 and diesel, daily from February 2026. Use for 'what was the import cost of diesel on 1 July', 'did pump prices follow refined costs', 'average price of 91 in August 2026'. National daily averages, published in batches weeks apart. Not today's price or a station's price (use gaspy-nz or fuelclock-nz), not the weekly margin and tax split (use mbie-fuel-prices-nz), and it gives no margin or profit figure."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "Commerce Commission"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.comcom.govt.nz/regulated-industries/fuel/quarterly-monitoring-reports/"
  thecolab.allowed_domains: "www.comcom.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ refined fuel costs and pump prices, by day

The Commerce Commission's estimate of what a litre cost to refine and ship to NZ on a
given day, beside the average pump price that day. For 91, 95 and diesel, from
1 February 2026. No key. Standard library only.

```bash
python3 skills/nz-fuel-refined-costs/scripts/cli.py prices
python3 skills/nz-fuel-refined-costs/scripts/cli.py prices --fuel diesel --date 2026-07-01 --json
python3 skills/nz-fuel-refined-costs/scripts/cli.py prices --fuel 91 --from 2026-08-01 --to 2026-08-31 --json
```

With no dates, `prices` gives the newest day published.

## Reading the answer

- Both figures are **NZ cents per litre and include excise, ETS and 15% GST**.
- `refined_cost_cents_per_litre` is an estimate built from benchmark prices, shipping and
  insurance for fuel from South Asian refineries. It leaves out terminal, storage and
  trucking costs. It is not what any one company paid.
- `retail_price_cents_per_litre` is the national mean pump price, from Gaspy.
- **The gap between them is not profit or margin.** The Commission says so itself. Report the
  two figures; do not call the difference a margin.
- One day's cost is a volatile spot estimate, and fuel sold that day was bought earlier.
- `meta.latest_data` is the newest day published. Say it. Figures come out in batches, and
  `meta.publication_notice` repeats what the page says about the next one.
- `meta.complete` is false when the period asked for runs past the data, a day is missing or
  `--limit` cut the list. `meta.warnings` says which.

## Limits

- Dates after the newest published day are refused (exit 2), not answered with an older price.
- The Commission can revise earlier days. This series uses different data from its quarterly
  fuel reports, so do not mix the two.
- It was set up in response to the Middle East conflict and may end. A `STALE` warning
  appears when the newest figure is more than 45 days old.
- For today's price use `gaspy-nz` or `fuelclock-nz`; for tax, importer cost and margin by week
  use `mbie-fuel-prices-nz`.
- [CC BY 4.0](https://www.comcom.govt.nz/using-our-website/copyright/) excludes identified third-party material. Credit the Commerce Commission and the providers in `meta.data_credits`.

Exit codes: 2 bad date or fuel, 4 blocked, 5 source down, 6 source changed.
See [references/source-notes.md](references/source-notes.md). Check with
`scripts/test_contract.py` (offline) and `scripts/smoke_test.py` (live).
