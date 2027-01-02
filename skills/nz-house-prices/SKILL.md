---
name: nz-house-prices
description: "Look up official New Zealand house sale prices: median and quartile sale prices, number of sales, and the government house price index, monthly since 1980 for the whole country, regions, councils and Auckland local boards. Use for 'what is the median house price in Hamilton', 'how have prices moved since 2021', 'are cheaper homes rising faster' or 'how many homes sold in Tauranga'. Does not value a single property, cover suburbs outside Auckland local boards, show listings or forecast prices. For rents use rental-bond-nz."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "housing-and-property"
  thecolab.source_owner: "Ministry for Cities, Environment, Regions and Transport"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "until the source links a new edition"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.hud.govt.nz/stats-and-insights/property-and-sales-statistics/about-the-dashboard"
  thecolab.allowed_domains: "www.hud.govt.nz"
  thecolab.last_verified: "2026-12-22"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ House Prices

Sale prices, sales counts and the house price index from the property and sales workbook that the housing ministry publishes each month.

## Commands

```bash
# Latest 12-month median, quartiles and number of sales; repeat --area to compare
python3 skills/nz-house-prices/scripts/cli.py price --area Hamilton --area Tauranga --json
# History, using 1, 3 or 12 month figures
python3 skills/nz-house-prices/scripts/cli.py price --area Hamilton --rolling 3 --from 2026-01 --json
# House price index and its change on a year earlier
python3 skills/nz-house-prices/scripts/cli.py index --area Franklin --from 2026-01 --json
# Index for the lowest-value quarter of homes (4 is the highest)
python3 skills/nz-house-prices/scripts/cli.py index --area Franklin --quartile 1 --json
# Area names
python3 skills/nz-house-prices/scripts/cli.py areas --query wai --area-type council --json
```

`price` and `index` return the latest period unless you give `--from` or `--to` (`YYYY-MM`). `--area-type` is `national`, `region`, `council` or `local-board`.

The workbook is about 22 MB. The first run downloads it to `~/.cache/nz-house-prices`, and later runs reuse it until the source links a new edition. The old edition is then removed, but only the files this skill wrote. Reading it takes several seconds.

## Reading the answers

- Say which kind of figure you are giving. `meta.figures` explains each field: a **median** or quartile is in dollars, the **index** is not dollars, and `sales_count` is a number of sales.
- Always give the period. Figures are labelled by their **last** month, so 12-month `2026-09` means October 2025 to September 2026. `period_description` says this in words.
- For change over a long time, use `index`. A median also moves when the mix of homes sold changes.
- Compare the index only with itself over time. Every area starts from about 1000 in 2018, so a higher index doesn't mean dearer homes.
- `annual_change_basis` says whether a change was `published` or `calculated`. The source leaves annual falls blank, so the CLI works those out from the index.
- Some small areas have no row for some months. A warning starting `INCOMPLETE` lists them; say so, and don't total or average the rest as if it were the whole range.
- `null` means the source left the figure out. It gives no prices below 50 sales.
- Some names match two areas: Wellington is a region and a city. Both come back, so name the one you use.
- Repeat `meta.warnings` that affect the answer.

Dates are when the sale was agreed. Sales are reported after settlement, so the newest figures are two to three months old. Every edition revises the whole history.

With `--json`, errors are JSON on stdout. Exit codes: 2 invalid or unknown input, 4 blocked, 5 source unavailable, 6 source format changed.

## Terms

[CC BY 4.0](https://www.mcert.govt.nz/copyright/). Credit the Ministry for Cities, Environment, Regions and Transport, and use the dashboard itself for publications, as the workbook asks. The ministry says the data is general information, not a current market value, and shouldn't be relied on for financial, investment or valuation decisions.

## Resources

- `scripts/cli.py` - commands; `scripts/workbook.py` - download, cache and Excel reader; `scripts/provenance.py` - result envelope
- `scripts/test_contract.py`, `scripts/smoke_test.py`
- `references/source-notes.md` - workbook layout and traps
