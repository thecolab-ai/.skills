---
name: au-grid-emissions
description: "Fetch daily electricity generation emissions, sent-out energy and carbon intensity in Australia's National Electricity Market from AEMO. Covers NEM-wide and regional CDEII settlement dates in the current summary file. Updated weekly. Excludes WA, NT and household emissions."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw,vic,qld,sa,tas"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "Australian Energy Market Operator (AEMO)"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://nemweb.com.au/Reports/Current/CDEII/CO2EII_SUMMARY_RESULTS.CSV"
  thecolab.allowed_domains: "nemweb.com.au"
  thecolab.last_verified: "2026-12-26"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian grid emissions

Use the Python 3 standard-library CLI for the latest settlement day in
[AEMO's Carbon Dioxide Equivalent Intensity Index (CDEII)](https://www.aemo.com.au/energy-systems/electricity/national-electricity-market-nem/market-operations/settlements-and-payments/settlements/carbon-dioxide-equivalent-intensity-index).
AEMO publishes daily figures in a weekly release.

```bash
python3 skills/au-grid-emissions/scripts/cli.py
python3 skills/au-grid-emissions/scripts/cli.py --region SA1 --json
python3 skills/au-grid-emissions/scripts/cli.py --week 1 --region Queensland
```

- Use `--day YYYY-MM-DD` for another settlement date in the printed range.
  The contract year can start in December of the previous calendar year.
  Give the settlement date and issue time in AEST (UTC+10 all year),
  plus the UTC retrieval time and source link.
- Use `--week` instead of `--day` for daily records from a published billing
  week in this contract year. Quote the dates and flag incomplete coverage.
- Select NEM for the whole market or NSW1, QLD1, SA1, TAS1 or VIC1 for
  one region. State names and abbreviations work too. The NEM row already includes the regions.
- Report sent-out generation in MWh, emissions in tonnes CO2-e and
  intensity in tonnes CO2-e per MWh as published. Regions refer to
  generation location. Consumption, interstate imports and a household's
  carbon footprint cannot be inferred. JSON preserves decimals as strings.
  See [source notes](references/source-notes.md).

[AEMO copyright permissions](https://www.aemo.com.au/privacy-and-legal-notices/copyright-permissions)
allow use for any purpose with accurate attribution of AEMO and its material.
Confidential and third-party-owned commissioned reports are excluded.
Credit Australian Energy Market Operator, CO2EII Summary Results,
including the first billing week excerpt from 23 December 2026 with
adjusted row count.
