---
name: nz-airport-capital-projects
description: "What Auckland, Christchurch and Wellington airports disclosed spending on named capital projects against forecast, plus their forward capital forecasts by year. Use for airport construction or infrastructure spending: terminal, runway, seawall, aircraft stands, 'over or under budget', capex. From the Commerce Commission disclosure workbook, in thousands of dollars. Not for flights, airport charges, other airports, or whether a project is approved or finished."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "auckland,wellington,canterbury"
  thecolab.category: "transport"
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
  thecolab.source_url: "https://www.comcom.govt.nz/regulated-industries/airports/regulated-airports-performance-and-data/information-disclosed-by-airports/"
  thecolab.allowed_domains: "www.comcom.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# New Zealand airport capital projects

Reads the Commerce Commission's airport information disclosure workbook, which
the regulated airports (Auckland, Christchurch, Wellington) fill in each year.

```bash
# Actual against forecast for a named project, latest disclosure year
python3 scripts/cli.py projects --airport wellington --project seawall
python3 scripts/cli.py projects --airport auckland --year 2025 --totals --json
# The same words across every disclosure since 2011
python3 scripts/cli.py projects --airport auckland --project "domestic" --year all
# Forward forecasts, year by year, from the latest price-setting disclosure
python3 scripts/cli.py forecasts --airport wellington --project seawall
python3 scripts/cli.py forecasts --by purpose --totals
# Airports, years and periods covered
python3 scripts/cli.py disclosures
```

Every command takes `--json` and downloads about 4 MB, so it takes a few seconds.

## Reading the answer

- **Units are $000.** 209,092 means about $209 million.
- **Disclosure years differ.** Wellington's year ends 31 March, the other two 30 June.
  Always give the period ending date with a figure.
- `actual_year` and `forecast_year` cover that one year. The `period_to_date` pair runs
  from the start of the current pricing period. Variances are the published
  proportions: -0.27 is 27% under forecast. A blank cell is `null`, never zero.
- In `forecasts`, `published_total` is the multi-year total for the line. It is not a
  single year's value. Forecasts date from `disclosure_year` and are not refreshed
  until the airport's next price-setting disclosure.
- **Forecast dates in the workbook are often a year out.** Each forecast is compared with
  the same amounts in the airport's annual comparison. Quote
  `annual_comparison_period_ending` when it is set, and mention that the workbook dates
  the figure differently when `date_check.workbook_dates_agree` is false. `null` means
  the date could not be checked.
- `line_type` separates projects from total lines. `--by purpose` gives capacity growth
  against renewal; the purpose total and the project total can differ in the source.
- Project names are the airport's own and change between disclosures (the Wellington
  seawall has had two names). An empty answer means no line matches, not no project.
- Spending does not show that a project is complete, approved, late or cancelled.
- `meta.workbook` gives the workbook version and release date. If `meta.partial` is
  true, tell the user what `skipped_reasons` says.

Exit codes: 2 bad airport or year (the message lists the years available), 4 blocked,
5 network failure, 6 the index or workbook changed.

Reuse: Commerce Commission material is [CC BY 4.0](https://www.comcom.govt.nz/using-our-website/copyright/)
unless marked as a third party's. Attribute the Commission.

For flight arrivals use `nz-airports`; for Commission decisions use `nz-comcom`.
Source structure and checks: `references/source-notes.md`.
