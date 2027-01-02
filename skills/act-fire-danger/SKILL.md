---
name: act-fire-danger
description: "Look up the four-day fire danger rating forecast for Canberra and the Australian Capital Territory by Canberra date or weekday. Excludes fire bans, permit decisions, live incidents and safety advice."
license: MIT
compatibility: "Requires Python 3.10+, Australia/Sydney zoneinfo and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "act"
  thecolab.category: "law-and-safety"
  thecolab.source_owner: "ACT Emergency Services Agency"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://esa.act.gov.au/"
  thecolab.allowed_domains: "esa.act.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Canberra and ACT fire danger ratings

Run from this directory

```bash
python3 scripts/cli.py
python3 scripts/cli.py --day tomorrow --json
```

Read the full [ACT Emergency Services Agency forecast](https://esa.act.gov.au/)
or use `--day today`, `--day tomorrow`, `--day "day after tomorrow"`,
a full weekday or a YYYY-MM-DD date. A weekday refers to the next occurrence
including today in Canberra. Dates outside today through three days ahead
return an input error. Each result pairs a Canberra date
with its published category. Report the date, territory, label, source and
UTC retrieval time together. Preserve `No Rating` literally if shown.

- The page labels four consecutive dates, normally starting today in Canberra
  (AEST or AEDT). The CLI fills in the year using that local calendar.
  If the block starts before today, report the stale warning. The issue time is unknown. A date match cannot detect delays within a day.
- Reported totals cover one forecast block before local filtering.
  If `partial` is true, report `skipped_count` and the affected dates in
  `skipped`. A requested day without a verified rating returns an error.
  The forecast can change. Fire bans, permit requirements, current incidents
  and warnings are separate. A failed check means the rating is unknown.

The [ESA copyright page](https://esa.act.gov.au/copyright) gives no explicit
reuse licence for this forecast. The [feeds licence](https://esa.act.gov.au/be-emergency-ready/warnings-alerts)
covers news alerts and current incidents. Check permission for other use,
including commercial reuse.

See `references/source-notes.md` for checks. Run `scripts/test_contract.py`
offline and `scripts/smoke_test.py` for one live lookup.

ESA robots.txt excludes /search/ and /search? but leaves the homepage forecast accessible.
