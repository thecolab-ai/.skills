---
name: nz-maternity-service-activity
description: "Where and how people give birth in New Zealand, by health district of residence, for each calendar year since 2008: home births, primary birthing units and hospitals; caesareans (elective and emergency), forceps, vacuum and spontaneous births; and whether a midwife or other lead maternity carer (LMC) or the hospital gave primary care. Use for questions such as the caesarean rate in Canterbury or how many people have home births. Not for a named hospital or midwife, finding a birthing unit (nz-birthing-units), waiting lists, stillbirths, or medical advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "health"
  thecolab.source_owner: "Te Whatu Ora - Health New Zealand, via Figure.NZ"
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
  thecolab.source_url: "https://figure.nz/table/Z01AVVAA8iA6cE4A"
  thecolab.allowed_domains: "figure.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ maternity service activity

Published yearly numbers and percentages from Health New Zealand's Report on
Maternity. Python standard library only; no key.

```bash
python3 skills/nz-maternity-service-activity/scripts/cli.py place --district Canterbury --json
python3 skills/nz-maternity-service-activity/scripts/cli.py place --place home --from 2018 --json
python3 skills/nz-maternity-service-activity/scripts/cli.py birth-type --district Canterbury --type caesarean --json
python3 skills/nz-maternity-service-activity/scripts/cli.py birth-type --type "emergency caesarean" --district all --json
python3 skills/nz-maternity-service-activity/scripts/cli.py carer --by ethnicity --json
python3 skills/nz-maternity-service-activity/scripts/cli.py carer --by district --group Northland --from 2020 --json
```

- `place` splits births by home, primary, secondary and tertiary facility.
- `birth-type` gives spontaneous, instrumental, assisted and caesarean births
  and the kinds within each. `--type caesarean` gives the total, elective and
  emergency.
- `carer` gives who provided primary maternity care: a lead maternity carer
  (LMC, usually a midwife), the hospital district (DHB), or unknown, `--by
  district`, `ethnicity`, `age`, `deprivation` or `parity`.
- `--district` takes one of the 20 health districts, or `all`; default is New
  Zealand. The `carer` table has no New Zealand total.
- Years are calendar years. Default is the latest; use `--year`, or `--from`
  and `--to`.

## Read the figures correctly

- **The district is where the person lives, not where they gave birth.** This does
  not show how busy a hospital is.
- Each answer has its own `denominator`. The three tables use different ones for
  the same district and year, so do not combine them or subtract one from another.
- In `birth-type`, `within` names the wider type a row belongs to. Caesarean
  section already includes elective and emergency: do not add them up.
- One birth is one person giving birth, also with twins. Only live births are
  counted. "Home" is an intended home birth.
- A primary facility is a community birthing unit; secondary and tertiary are
  hospitals, tertiary with the most specialised care.
- Where the source has no row, for example no primary facility births for a
  district, the record has `value: null` and a note. That is not a published 0.
- Hospital coding changed on 1 July 2019, and claim rules for primary care on
  29 November 2021. Changes around those dates may not be real.
- The report comes out about a year after the year it covers.

This is published statistics, not advice about where or how to give birth.

## Answers

JSON is `{meta, results}`. Records have `value`, `denominator`, `percent` and the
published interval (`percent_low`, `percent_high`). `meta` has the table's
address, the file address, the release date, the end date of the data, the
retrieval time (UTC), the licence, and `warnings`. `edition_confirmed: false`
with a warning means the search on Figure.NZ could not settle which edition is
newest. `partial: true` with `skipped` means odd rows were left out. An unknown
district, type, group or year is an error (exit 2) that lists the choices.

Each run makes two requests, five seconds apart (the site's crawl delay).

Credit "Te Whatu Ora - Health New Zealand, via Figure.NZ" (CC BY 4.0). See
[references/source-notes.md](references/source-notes.md) for the source and its
limits. Tests: `scripts/test_contract.py` (offline) and `scripts/smoke_test.py`.
