---
name: au-auction-results
description: "Check Australian weekly auction counts and clearance rates in Sydney, Melbourne, Brisbane, Adelaide and Canberra from My Housing Market via Property Update. Includes the published national average clearance rate when available, plus Sydney and Melbourne regional results and median prices. No individual sales, national totals or forecasts."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw,vic,qld,sa,act"
  thecolab.category: "housing-and-property"
  thecolab.source_owner: "Property Update"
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
  thecolab.source_url: "https://propertyupdate.com.au/this-weekends-auction-results-what-happened-in-sydney-melbourne-brisbane-adelaide-canberra/"
  thecolab.allowed_domains: "propertyupdate.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian weekly auction results

Use the [weekly Property Update report](https://propertyupdate.com.au/this-weekends-auction-results-what-happened-in-sydney-melbourne-brisbane-adelaide-canberra/)
for My Housing Market figures. Other providers may use different methods.

```bash
python3 skills/au-auction-results/scripts/cli.py cities
python3 skills/au-auction-results/scripts/cli.py regions Sydney --json
python3 skills/au-auction-results/scripts/cli.py regions Melbourne
```

- `cities` gives auction counts and clearance percentages for the week,
  previous week and same week last year for the five capitals covered.
  `meta.national_average_clearance` is the article's stated average for the
  report week when available. Keep the table's NA values even if the article
  compares a different period such as the final reporting week last year.
- `regions` gives **reported results**, clearance percentages and median
  prices in AUD. It also includes separate Houses, Units and Total rows.
  Keep them separate from geographic regions. A city's auction count
  can differ from its number of reported results.
- Preserve any warning when `regional_sum` differs from `published_total`.
  Coverage is then unknown. Do not replace the publisher's total with the
  sum. NA or JSON null means unknown. `meta.total` counts source rows,
  including summary rows. `returned` counts usable rows. Report any
  `skipped_count` and the names in `skipped`. Each table is on one page.
- `latest_data` is the Saturday ending the report week. The freshness check
  uses Sydney time (AEST/AEDT). Flag reports over 10 days old, including
  during seasonal breaks. Retrieval time is UTC.

Credit My Housing Market via Property Update. The site claims copyright
and gives [general information only](https://propertyupdate.com.au/important-information/).
No open licence or commercial reuse grant was identified. See the
[disclaimer](https://propertyupdate.com.au/disclaimer-refunds-privacy-information/)
and [source notes](references/source-notes.md).

The site’s robots.txt excludes /search/ and permits the public pages read here.
