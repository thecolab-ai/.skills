---
name: nz-public-service-workforce
description: "Look up staff numbers, contractor and consultant spending, average salaries and gender pay gaps at New Zealand government departments and Crown entities, from the Public Service Commission. Use for \"how many people work at MBIE\", \"which departments have grown\", \"how much did Health NZ spend on consultants\", \"average salary at Customs\" or \"what do policy analysts earn in the public service\". Gives agency totals and averages, not individual salaries or chief executive pay, and does not cover councils, schools or hospital job types."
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
  thecolab.source_url: "https://www.publicservice.govt.nz/data/workforce-data/public-sector-composition/workforce-size"
  thecolab.allowed_domains: "www.publicservice.govt.nz"
  thecolab.last_verified: "2026-12-22"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ public service workforce

Staff numbers, contractor spend and pay by agency. Files are found through the Commission's pages, so a new quarter is
picked up without a change here.

## Commands

```bash
python3 skills/nz-public-service-workforce/scripts/cli.py headcount MBIE
python3 skills/nz-public-service-workforce/scripts/cli.py headcount --all --json
python3 skills/nz-public-service-workforce/scripts/cli.py headcount Customs --history
python3 skills/nz-public-service-workforce/scripts/cli.py contractors "Health NZ" --from 2024
python3 skills/nz-public-service-workforce/scripts/cli.py pay "Ministry of Education" --all-years --json
python3 skills/nz-public-service-workforce/scripts/cli.py occupations
```

| Command | Covers | Updated |
|---|---|---|
| `headcount` | departments, Crown entities, Police, Defence Force | quarterly |
| `headcount --history` | departments only, each 30 June since 2000 | quarterly |
| `contractors` | departments from 2018, others from 2023 | quarterly |
| `pay`, `occupations` | departments only, at 30 June | yearly |

Agency names can be part of a name, or common initials. An unknown name is an error that lists the names in that file.
All commands take `--json`.

## Answering

- **Give the date.** Staff numbers and pay are usually from different dates.
- **Contractor spend is counted from 1 July.** A September figure is 3 months and a June figure is 12; see `months`.
  Never compare different lengths or call a December figure "the quarter".
- `opex_nzd` is day-to-day spending and `capex_nzd` is spending on building assets. The government's target covers opex.
- The source's "Total all Agencies" spend row leaves out Public Service departments.
- Staff numbers are full-time equivalents, not people. `headcount` in the pay results counts people.
- `null` or "not published" means the source left it blank: withheld for privacy, or zero. Never report it as zero.
- A name can match several agencies (for example "Education"). Pick the right row before quoting it.

## Terms

[CC BY 4.0](https://www.publicservice.govt.nz/terms-and-conditions-copyright), credit Te Kawa Mataaho Public Service
Commission. The site has no robots.txt.

## Resources

- `scripts/cli.py`, `scripts/workforce.py`, `scripts/test_contract.py`, `scripts/smoke_test.py`
- `references/source-notes.md` — files and traps
