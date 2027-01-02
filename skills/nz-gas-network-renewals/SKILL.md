---
name: nz-gas-network-renewals
description: "Planned and actual spending on replacing New Zealand gas pipes, stations and valves, and the condition grades the networks report for them. Covers the regulated gas networks: Powerco, Vector, GasNet, First Gas distribution and transmission. Use for gas network renewal forecasts, asset management plan figures or ageing gas pipes. From Commerce Commission disclosures, in thousands of dollars. Not for gas prices, outages, leaks, gas supply, LPG or whether a street's pipe is safe."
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
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.comcom.govt.nz/regulated-industries/gas-pipelines/gas-pipelines-performance-and-data/information-disclosed-by-gas-pipeline-businesses/"
  thecolab.allowed_domains: "www.comcom.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# New Zealand gas network renewals

Reads the Commerce Commission's gas information disclosure files, which hold what
each regulated gas network reports about its own assets and plans.

```bash
# Planned replacement and renewal spending, all five networks, latest plan
python3 scripts/cli.py renewals
python3 scripts/cli.py renewals --business vector --price constant --json
# The plan by asset type (constant prices, next six years)
python3 scripts/cli.py renewals --business powerco --asset station
# What was actually spent, by year or by asset type
python3 scripts/cli.py spending --business gasnet --year all
python3 scripts/cli.py spending --business firstgas-transmission --by asset
# Reported condition: what is graded 1 or 2, or due for replacement in five years
python3 scripts/cli.py condition --business powerco --needs-work
```

`--business` is `gasnet`, `vector`, `powerco`, `firstgas-distribution` or
`firstgas-transmission`. `--year` is a disclosure year, `latest` or `all`.
Every command takes `--json`.

## Reading the answer

- **Units are $000.** 7,452 means about $7.5 million. Year ends differ (30 June for
  GasNet and Vector, 30 September for Powerco and First Gas), so quote the period.
- Say whether a forecast is nominal (includes expected inflation) or constant price.
  The asset breakdown is published in constant prices only.
- A plan's first year is the year of the plan. Plans are not commitments.
- Condition grades are shares of an asset class: 1 is end of serviceable life, 2 is
  material deterioration with intervention likely within 3 years, 3 is normal
  deterioration, 4 is good or as new. `graded: false` means no grades were reported.
  It does not mean the asset is fine. Impossible grade shares are omitted and flagged in `skipped_reasons`.
- `forecast_replacement_next_5_years` is filled in differently by each network. Read it
  with `replacement_scale` (`percent` or `proportion`) and do not rank networks on it.
- `null` is a blank or NA in the source, never zero.
- Transmission plans before the 2025 disclosure carry no dates in the file. The skill
  refuses to guess their years. Actual transmission spending before 2025 has a
  disclosure year only.
- If `meta.partial` is true, say what `skipped_reasons` lists.
- These are the networks' own reports. They do not show the state of a particular street,
  a leak or a safety risk. For a gas smell, call 111 or the network.

`meta.sources` gives each file's version and release date. Exit codes: 2 bad network or
year (years available are listed), 4 blocked, 5 network failure, 6 changed files.

Reuse: Commerce Commission material is [CC BY 4.0](https://www.comcom.govt.nz/using-our-website/copyright/)
unless marked as a third party's. Attribute the Commission.

For gas production, use and retail customers use `nz-gas-market`.
File structure and checks: `references/source-notes.md`.
