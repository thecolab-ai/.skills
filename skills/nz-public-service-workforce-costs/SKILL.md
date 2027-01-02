---
name: nz-public-service-workforce-costs
description: "Look up New Zealand Public Service redundancies and pay costs each June year: how many staff each government department made redundant since 2000, what redundancies cost in total and on average, performance pay, salary cost by occupation, how many public servants earn over $100,000, and total Crown spending on staff. Use for \"how many people did MSD make redundant\", \"what did Public Service redundancies cost\", \"how many public servants earn over 200k\" or \"what do we spend on managers\". Not a department's payout bill, average salaries, pay gaps, staff numbers or contractor spending, named people, or your own redundancy entitlement."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "government"
  thecolab.source_owner: "Public Service Commission Te Kawa Mataaho"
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
  thecolab.source_url: "https://www.publicservice.govt.nz/data/workforce-data/remuneration-pay/workforce-costs"
  thecolab.allowed_domains: "www.publicservice.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ Public Service workforce costs

Redundancies, performance pay, salary costs and high-pay counts for the Public Service, by June year, from the Public
Service Commission.

## Commands

```bash
python3 skills/nz-public-service-workforce-costs/scripts/cli.py redundancies MSD --json
python3 skills/nz-public-service-workforce-costs/scripts/cli.py redundancies --year 2025
python3 skills/nz-public-service-workforce-costs/scripts/cli.py payments --year 2026 --json
python3 skills/nz-public-service-workforce-costs/scripts/cli.py salary-cost --year 2026
python3 skills/nz-public-service-workforce-costs/scripts/cli.py over-100k --json
python3 skills/nz-public-service-workforce-costs/scripts/cli.py crown
```

| Command | Answers |
|---|---|
| `redundancies [DEPARTMENT]` | one department every year since 2000, or every department in one year, with the Public Service total |
| `payments` | across the Public Service: redundancy cost and average, performance pay, superannuation membership |
| `salary-cost` | base salary cost each year; `--year` splits one year by occupation, `--occupation` follows one group from 2007 |
| `over-100k` | staff paid $100,000 or more in $10,000 bands, latest two June years |
| `crown` | spending on staff by core Crown and total Crown, latest six June years |

Department names, short names and common initials all work. Unknown names and years are errors. All commands take `--json`.

## Answering

- **There is no redundancy cost by department.** Give the department's count and the system-wide cost as separate facts.
  Do not multiply one by the average.
- **`null` ("not published") is not zero.** A department with no row had closed or not yet opened, or was not listed.
- 2026 means the year from 1 July 2025 to 30 June 2026.
- **Public Service covers departments and departmental agencies.** It excludes hospitals, schools, police, armed forces and councils.
- Departments change. Primary Industries took in Fisheries, for example, so a run of years may not compare like with like.
- `salary-cost` is approximate and covers base salary only. `crown` is everything paid to staff, for far more bodies. They
  are not two versions of one number.
- `over-100k` counts total pay for the year, including any redundancy payment, and leaves out chief executives.
  It also covers six selected agencies outside the Public Service. An incomplete set of bands gives a null total.
- For staff numbers, average pay, pay gaps or contractors use `nz-public-service-workforce`.

## Terms

[CC BY 4.0](https://www.publicservice.govt.nz/terms-and-conditions-copyright). Credit the Public Service Commission Te Kawa
Mataaho.

## Resources

- `scripts/cli.py`, `scripts/psc.py`, `scripts/skillbase.py`, `scripts/test_contract.py`, `scripts/smoke_test.py`
- `references/source-notes.md`: files and checks
