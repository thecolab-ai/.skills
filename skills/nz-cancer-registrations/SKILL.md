---
name: nz-cancer-registrations
description: "Look up historical New Zealand cancer registrations, age-standardised rates and reported intervals by health district, sex, cancer type and year in the Figure.NZ workbook. The series lags Health NZ releases. No forecasts, personal risk or advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "health"
  thecolab.source_owner: "Health New Zealand via Figure.NZ"
  thecolab.source_type: "mixed"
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
  thecolab.source_url: "https://figure.nz/table/2CJkHJe1XaAhyRsD"
  thecolab.allowed_domains: "figure.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Historical cancer registrations

Read the [Figure.NZ table and source workbook](https://figure.nz/table/2CJkHJe1XaAhyRsD)
for a specific New Zealand registration year. At verification the file
covered **2001 to 2023**. The [Health NZ cancer web tool](https://www.healthnz.govt.nz/about-us/health-data/data-sets-and-collections/cancer-data-and-statistics/cancer-web-tool)
already reports newer national figures. Use this lookup only for the
historical series. Revisions may change earlier figures.

Run from this directory. Figure.NZ robots.txt asks for at least five seconds between requests, including across calls.

```bash
python3 scripts/cli.py --year 2023 --json
python3 scripts/cli.py --year 2023 --district "West Coast" --cancer Lung --sex all --json
python3 scripts/cli.py --year 2022 --district "West Coast" --cancer Bladder --sex male --json
python3 scripts/cli.py --year 2023 --cancer all --sex all --json
python3 scripts/cli.py --year 2023 --district Waitematā --cancer C50 --sex female --json
```

- Default geography is All New Zealand (also NZ or New Zealand). Use the
  health district name. Capital and Coast also matches Capital & Coast.
  Case, macrons, quote and dash styles and repeated spaces are ignored.
- Omitting `--cancer` gives the selected common cancers. Supply a name
  like Lung or Lung cancer, a full label, or a complete code such as
  C33-C34. For published totals across all cancers use `--cancer all`.
  National totals come from the overview and sex series. District
  subtotals can differ. Keep `meta.worksheet` with the figures.
- Omitting `--sex` returns the published groups. `--sex all` selects
  only the source’s AllSex series. Other choices are `male` and `female`.
  Only some cancer types appear in each group. An unavailable combination
  gives exit 2 on a complete worksheet. If skipped rows could explain a
  missing match, the command exits 6. Never add AllSex and sex-specific rows.
- Counts are new registrations of primary tumours. One person can have
  multiple tumours. Do not treat the selected common types as all cancers.
  Rates and both interval bounds are per 100,000 population, age-standardised
  to the WHO World Standard Population. Small numbers can produce unstable
  rates. The workbook supplies no confidence level in the column headings.
- Keep a reported count even when `rate_marker` is S. Rate and bounds
  are then null. Do not reconstruct them. Quote the registration year,
  district, cancer code where supplied and sex. No personal risk estimates or advice.
- `latest_data` is the newest registration year in this file. Years are
  New Zealand calendar years. Retrieval is UTC. One worksheet without
  paging. Report `partial`, any `skipped` worksheet row numbers, uneven
  coverage and the number of unavailable rates among matches.
  `total` covers the relevant series across years and `returned` counts matching rows.

Credit Health New Zealand via Figure.NZ. Figures extracted and reformatted
under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
See the [Figure.NZ terms](https://figure.nz/get-involved/our-terms)
and [source notes](references/source-notes.md).
