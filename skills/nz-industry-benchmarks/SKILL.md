---
name: nz-industry-benchmarks
description: "Published financial benchmarks for New Zealand businesses by industry and turnover size, from the Stats NZ business performance benchmarker. Use for 'typical gross profit margin for a small cafe', 'wages as a share of turnover for builders', current ratio, quick ratio, stock turnover, return on equity or assets, and total industry income, spending, profit, assets, business and employee counts for up to 483 industries over three years. Not advice, not a score for one business, not regional figures, and not business survival rates."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Stats NZ"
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
  thecolab.source_url: "https://www.stats.govt.nz/experimental/business-performance-benchmarker/"
  thecolab.allowed_domains: "www.stats.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ industry benchmarks

Read the experimental [Stats NZ business performance benchmarker](https://www.stats.govt.nz/experimental/business-performance-benchmarker/): eight ratios by turnover band for 228 industries, and industry totals for 483.

```bash
python3 skills/nz-industry-benchmarks/scripts/cli.py industries --words cafe
python3 skills/nz-industry-benchmarks/scripts/cli.py ratios --industry "Cafes and restaurants" --size small --json
python3 skills/nz-industry-benchmarks/scripts/cli.py ratios --industry H451100 --ratio wages
python3 skills/nz-industry-benchmarks/scripts/cli.py financials --industry H451100 --year 2025
python3 skills/nz-industry-benchmarks/scripts/cli.py financials --industry "house construction" --variable profit --json
```

## Workflow

1. Find the industry with `industries --words`. Use its code when names are close. `industries` shows up to 50 by default. `ratios` and `financials` accept matches for up to 10 industries. The two source files spell a few names differently, so the code is the safe key
2. Use `ratios` for one kind of business. Sizes are `micro`, `small`, `medium` and `large`. Give the `turnover_band_nzd` with the answer: the dollar limits differ by industry
3. Use `financials` for whole-industry totals. Years and `--variable` are optional
4. Quote the financial year, the median and the published low and high

## Read the results correctly

- **Ratios are as published.** A gross profit ratio of 0.64 is 64 cents of each dollar of turnover. Stock turnover is times per year. Stats NZ does not say in the file what share of businesses sits between `low` and `high`
- **`null` is not zero.** `published` keeps the source text: `n/a` not available, `C` confidential, `S` suppressed. A median of `0` is a real published value
- **Quality:** ratios come from Inland Revenue tax data. Income, spending, profit and assets sit below the design level of the main survey: repeat the `accuracy` text beside them. It does not cover the two counts, which are February snapshots
- Most industries without ratios still have totals. The command says so instead of returning nothing
- These figures describe industries. Do not turn them into a verdict on someone's business

## Limits

- Annual. Stats NZ publishes one edition at a time, so older ratio years are not offered
- [robots.txt](https://www.stats.govt.nz/robots.txt) asks for 10 seconds between requests. A first run takes about 10 to 20 seconds. Files are kept for one day in `$XDG_CACHE_HOME/thecolab-stats-nz` (default `~/.cache`)
- Licence: [CC BY 4.0](https://www.stats.govt.nz/about-us/copyright/) unless otherwise stated. Attribute Stats NZ

See `references/source-notes.md` for files and columns. Tests: `scripts/test_contract.py` (offline) and `scripts/smoke_test.py` (live).
