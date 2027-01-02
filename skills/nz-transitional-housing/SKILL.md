---
name: nz-transitional-housing
description: "How many transitional housing places are contracted in New Zealand, a region or a council area, and how many homeless households are housed by, or waiting for, Housing First and Rapid Rehousing. Also households in Sustaining Tenancies. Monthly official counts since 2017 from the government housing dashboard. Use for 'how many transitional housing places does Hamilton have', 'how many people are waiting for Housing First in Auckland' or 'has rapid rehousing grown'. Not vacancies, how to get a place, provider contacts, or the state house waiting list and emergency housing motels (use public-housing-nz)."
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
  thecolab.source_url: "https://www.hud.govt.nz/stats-and-insights/the-government-housing-dashboard/further-information"
  thecolab.allowed_domains: "www.hud.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ Transitional Housing

Counts from the government housing dashboard workbook: contracted transitional housing places, and households in the programmes that help people out of homelessness.

## Commands

```bash
# Places: national and regional, newest month
python3 skills/nz-transitional-housing/scripts/cli.py places --json
# One council or region, or its history
python3 skills/nz-transitional-housing/scripts/cli.py places --area Hamilton --json
python3 skills/nz-transitional-housing/scripts/cli.py places --area "Hamilton City" --from 2025-11 --json
# Every council
python3 skills/nz-transitional-housing/scripts/cli.py places --area-type council --json
# Households housed and waiting: housing-first, rapid-rehousing or sustaining-tenancies
python3 skills/nz-transitional-housing/scripts/cli.py households --area Auckland --json
python3 skills/nz-transitional-housing/scripts/cli.py households --programme rapid-rehousing --json
# Area names and the months they cover
python3 skills/nz-transitional-housing/scripts/cli.py areas --json
```

Without `--from` or `--to` (`YYYY-MM`) you get the newest month. `households` is national and regional only: the source has no council figures.

Each run downloads the current workbook, about 11 MB, and takes a few seconds.

## Reading the answers

- **A contracted place is not a vacancy.** It is a space for a household, with support, that was contracted at month end. This data can't say whether anything is free or how to get in.
- `households_waiting` counts people waiting for that programme. It is not the state house waiting list. For that, and for emergency housing grants, use `public-housing-nz`.
- `null` with a `note` means the source hides or lacks the figure. Never read it as zero or work it out from totals.
- `0` is what the source published. It can mean the programme isn't run in that region.
- `provisional: true` marks the newest three months of Housing First and Rapid Rehousing. The source revises them every month.
- Some names match a region and a council, such as Wellington or Waikato. Both come back, so name the one you use. Add "City", "District" or "Region" to get one.
- Regions are the ministry's own. "Central", "Southern" and "East Coast" are not regional councils.
- Always give the month, and repeat any warning that starts `INCOMPLETE` or `STALE`.

For who provides Sustaining Tenancies support in a town, use `nz-sustaining-tenancies`.

With `--json`, errors are JSON on stdout. Exit codes: 2 invalid or unknown input, 4 blocked, 5 source unavailable, 6 source format changed.

## Terms

[CC BY 4.0](https://www.mcert.govt.nz/copyright/), except third-party material. Credit the Ministry for Cities, Environment, Regions and Transport. The workbook asks people to use the [dashboard](https://www.hud.govt.nz/stats-and-insights/the-government-housing-dashboard/transitional-housing) itself for publications.

## Resources

- `scripts/cli.py` - commands; `scripts/xlsx.py` - Excel reader; `scripts/periods.py` - areas and months; `scripts/core.py` - fetching, errors and output; `scripts/provenance.py` - result envelope
- `scripts/test_contract.py`, `scripts/smoke_test.py`
- `references/source-notes.md` - workbook layout, definitions and traps
