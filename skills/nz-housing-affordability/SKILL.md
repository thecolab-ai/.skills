---
name: nz-housing-affordability
description: "How affordable housing is in New Zealand and each council area, from official figures: how many times the median household income a typical home costs (house price-to-income ratio, quarterly since 2001), whether renting, saving a deposit or paying a mortgage has got easier or harder, and what share of renting households spend 30%, 40% or 50% of income on rent. Use for 'house price to income ratio in Queenstown', 'has rent become more affordable in Hamilton' or 'rental stress in Rotorua'. Not house sale prices (nz-house-prices), current rents (rental-bond-nz), borrowing power, mortgage or budget sums, or advice on buying."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "housing"
  thecolab.source_owner: "Ministry for Cities, Environment, Regions and Transport"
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
  thecolab.source_url: "https://www.hud.govt.nz/stats-and-insights/local-housing-statistics/about-the-local-housing-statistics-dashboard"
  thecolab.allowed_domains: "www.hud.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ Housing Affordability

Official measures from the housing ministry's Local Housing Statistics and Change in Housing Affordability Indicators workbooks.

## Commands

```bash
# How many years of household income a typical home costs; repeat --area to compare
python3 skills/nz-housing-affordability/scripts/cli.py ratio --area "Queenstown Lakes" --area Dunedin --json
python3 skills/nz-housing-affordability/scripts/cli.py ratio --area "New Zealand" --from 2016-06 --json
# Has renting, saving a deposit or paying a mortgage become more affordable?
python3 skills/nz-housing-affordability/scripts/cli.py change --area Hamilton --json
python3 skills/nz-housing-affordability/scripts/cli.py change --area Wellington --area-type region --indicator rent --from 2024-06 --json
# Share of renting households spending 25%, 30%, 40% or 50% of income on rent (census)
python3 skills/nz-housing-affordability/scripts/cli.py rent-share --area Rotorua --json
# Newest figure for every area
python3 skills/nz-housing-affordability/scripts/cli.py ratio --all --json
```

Without `--from` or `--to` (`YYYY-MM`) you get the newest figure. Quarters are named by their last month. `ratio` and `change` default to New Zealand. `rent-share` has councils only.

| Command | Question | Areas |
|---|---|---|
| `ratio` | How expensive is this area for its incomes? | national, council |
| `change` | Is it getting easier or harder here? | national, region, council |
| `rent-share` | How many renters are under strain? | council, census years |

## Reading the answers

- `price_to_income_ratio` is the median sale price divided by the median yearly household income **after tax**. Say "after tax", because many quoted ratios use income before tax.
- **In `change`, up is better.** A positive `annual_change_percent` means incomes grew faster than that cost. It describes a household on the median income, not everyone.
- **Never use `change` to say one area is more affordable than another.** The ministry says it can't show that. Use `ratio` to compare areas.
- `null` means the source has no figure. A change with no year before it is also `null`.
- Small councils can lack the newest quarter. You then get their last published one, with a warning. Give its date.
- `rent-share` groups overlap: households at 50% are also in the 40%, 30% and 25% groups. Don't add them.
- Give the quarter or census year. Repeat warnings that start `STALE` or `INCOMPLETE`.
- Some names match a region and a council. Both come back unless you add `--area-type`.

For sale prices use `nz-house-prices`, and for current rents use `rental-bond-nz`.

With `--json`, errors are JSON on stdout. Exit codes: 2 invalid or unknown input, 4 blocked, 5 source unavailable, 6 source format changed.

## Terms

[CC BY 4.0](https://www.mcert.govt.nz/copyright/), except third-party material. Credit the Ministry for Cities, Environment, Regions and Transport. The workbooks ask people to use the [dashboard](https://www.hud.govt.nz/stats-and-insights/local-housing-statistics/key-data) itself for publications.

## Resources

- `scripts/cli.py` - commands; `scripts/xlsx.py` - Excel reader; `scripts/periods.py` - areas and periods; `scripts/core.py` - fetching, errors and output; `scripts/provenance.py` - result envelope
- `scripts/test_contract.py`, `scripts/smoke_test.py`
- `references/source-notes.md` - definitions, files and traps
