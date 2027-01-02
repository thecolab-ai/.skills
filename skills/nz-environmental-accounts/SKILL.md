---
name: nz-environmental-accounts
description: "Stats NZ's yearly environmental-economic accounts for New Zealand as a whole: what councils and central government spend on environmental protection (wastewater, solid waste, pest management, air and water quality), environmental taxes (transport, energy, pollution, by industry, and as a share of all tax), the marine economy's GDP and jobs (fishing, shipping, offshore minerals, marine tourism), and renewable electricity's asset value and generation (hydro, geothermal, wind, solar). Use for 'how much do councils spend on wastewater', 'how much environmental tax is collected' or 'how many people work in the marine economy'. National totals for years ended March. Not for one council's budget or rates, greenhouse gas emissions (use stats-nz), live power generation (use nz-electricity) or environmental quality readings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "Stats NZ"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.stats.govt.nz/information-releases/environmental-economic-accounts-data-to-2024/"
  thecolab.allowed_domains: "www.stats.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Environmental-economic accounts

Run from this folder. Each account is one command. Words after it narrow the series, and all must match.

```bash
python3 scripts/cli.py expenditure councils wastewater
python3 scripts/cli.py expenditure central --from 2015 --json
python3 scripts/cli.py tax base --json
python3 scripts/cli.py tax agriculture --from 2020
python3 scripts/cli.py marine "total marine economy" --json
python3 scripts/cli.py energy hydro --year 2020
```

Each command takes about 12 seconds, because the site's robots.txt asks for ten seconds between requests.

| Command | Years | Holds |
|---|---|---|
| `expenditure` | 2009 on | protection spending by sector and purpose, in dollars and as a share of that sector's spending |
| `tax` | 1999 on | environmental tax by base, by paying industry, and beside all government tax |
| `marine` | 2007 on | GDP, earnings and jobs by marine industry |
| `energy` | 2007 on | asset value ("closing stock"), resource rent and GWh by renewable source |

## Reading the answer

- Always give the `unit`. Accounts use different scales: `$ million` for spending and tax, `$ thousand` for most marine and energy dollars.
- `year_ended_march` 2024 means April 2023 to March 2024. Dollars are in current prices, so growth includes inflation.
- Spending has two parts. "Final consumption expenditure" is running costs and "gross fixed capital formation" is investment in assets. Quote them separately.
- Say when a figure is `provisional`. A null `value` was missing or unreadable. It is not zero.
- The spending account is experimental and shows councils as one national total. It cannot answer for a single council.
- In `tax`, series starting "All taxes" are not environmental taxes. "Paid by" is the industry that paid.
- No match is an error listing the series that exist. If `meta.partial` is true, name what is in `meta.skipped`.

`meta.latest_data` is the last year covered and `meta.released` the publication date. Quote `meta.release_page` or `meta.source_url`, and credit Stats NZ ([CC BY 4.0](https://www.stats.govt.nz/about-us/copyright/)).

Exit codes: 2 bad input or no such series, 4 blocked, 5 source down, 6 the page or file changed. Details are in [source notes](references/source-notes.md).
