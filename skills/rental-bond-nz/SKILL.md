---
name: rental-bond-nz
description: "Look up New Zealand market rent and rental bond statistics from Tenancy Services (MBIE): the current weekly rent range for a suburb by property type and bedrooms, and monthly or quarterly median rent, quartiles and bond counts by council, region or SA2 suburb. Use for 'what is the going rent in Avondale', 'median rent in Hamilton over time' or 'how many bonds were lodged'. Does not cover house sale prices, individual listings, social housing or tenancy disputes."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "housing-and-property"
  thecolab.source_owner: "Ministry of Business, Innovation and Employment"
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
  thecolab.source_url: "https://www.tenancy.govt.nz/about-tenancy-services/data-and-statistics/rental-bond-data/"
  thecolab.allowed_domains: "catalogue.data.govt.nz,www.tenancy.govt.nz"
  thecolab.last_verified: "2026-12-22"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Rental Bond NZ

Read-only CLI for the rental bond files and market-rent pages that Tenancy Services publishes. No key or browser is needed.

## Commands

```bash
python3 skills/rental-bond-nz/scripts/cli.py <command> [flags]
```

- `market-rent --area "City - Suburb" [--property-type TYPE] [--bedrooms N|N+] [--json]` - current six-month rent range for a suburb. `--city` with `--suburb` also works, and a suburb name alone works when only one place has it.
- `areas --query TEXT [--city CITY] [--limit N] [--json]` - find the exact `City - Suburb` names that `market-rent` accepts
- `bonds [--scope tla|region|quarter] [--area NAME] [--from YYYY-MM] [--to YYYY-MM] [--limit N] [--json]` - rent and bond counts over time. Without `--area`, or with `--area All`, the rows are national.
- `datasets [--query Q] [--limit N] [--json]` - list the source files and related data.govt.nz records

| `--scope` | Areas | Periods |
|---|---|---|
| `tla` (default) | councils | monthly since 1993 |
| `region` | regional council areas | monthly since 1993 |
| `quarter` | SA2 suburbs, by dwelling type and bedrooms | quarterly since 2020 |

### Examples

```bash
python3 skills/rental-bond-nz/scripts/cli.py market-rent --area "Auckland - Avondale" --property-type house --bedrooms 3 --json
python3 skills/rental-bond-nz/scripts/cli.py areas --query avond --json
python3 skills/rental-bond-nz/scripts/cli.py bonds --area Hamilton --from 2026-01 --json
python3 skills/rental-bond-nz/scripts/cli.py bonds --scope quarter --area Avondale --from 2026-07 --json
python3 skills/rental-bond-nz/scripts/cli.py datasets --json
```

## Reading the answers

- Rents are NZ dollars per week. State the period with every figure. For `bonds` that is the row's own `time_frame` (with `--scope quarter`, the first month of the quarter: `2026-07` is July to September 2026); `latest_data` is the newest row's `time_frame` and `file_covers` is how far the whole file goes. `--from` and `--to` return every quarter they touch. For `market-rent`, `latest_data` holds the six-month window.
- `market-rent` covers only the six-month window the source shows now. `--period` checks that window's first month; use `bonds` for history.
- The largest size is pooled, such as `5+ bedrooms`. `--bedrooms 5` returns no row for it and warns; `--bedrooms 5+` returns the pooled figure. Never give it as the rent for exactly five.
- `market-rent` suburbs and `bonds --scope quarter` areas have different boundaries. The quarterly file uses Stats NZ SA2 areas, so one suburb can match several of them. Don't average their medians.
- Repeat the `warnings`. One of them is the source's own caution that one-bedroom figures may be wrong.
- Some areas have no row for some periods. Warnings starting `INCOMPLETE` name every matching area with no row at all, and up to ten with some missing; `areas_with_missing_periods` in the JSON lists them all. Don't total the rest as if it were the whole range.
- Counts are rounded to base 3, and results from fewer than 5 bonds are suppressed. `null` means suppressed or unknown, not zero.
- In quarterly rows, `bedrooms` is the source's own label: `ALL` is every size and `NA` is not recorded. `location_named: false` means the area code is not in the 2018 name list.
- `bonds --limit` keeps the oldest rows first. Check `matched` and `truncated`, or narrow with `--from`.
- The bond data covers private landlords only.

Errors go to stdout as `{"error", "message"}` with `--json`. Exit codes: 2 invalid or unknown input, 4 blocked, 5 source unavailable, 6 source format changed or request rejected. The site sometimes blocks automated requests; report that as a block, not as missing data.

## Terms

- Rental bond files: [CC BY 3.0 NZ](https://www.tenancy.govt.nz/about-tenancy-services/data-and-statistics/rental-bond-data/), crediting the Ministry of Business, Innovation and Employment.
- SA2 names in `references/sa2-2018-names.csv`: Stats NZ, CC BY 4.0.

## Resources

- `scripts/cli.py`, `scripts/test_contract.py`, `scripts/smoke_test.py`
- `references/api-notes.md` - source pages, fields and traps
- `references/source-notes.md` - ownership and access
- `references/sa2-2018-names.csv` - area code names
