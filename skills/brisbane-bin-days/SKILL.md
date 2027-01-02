---
name: brisbane-bin-days
description: "Check Brisbane City Council, Queensland, Australia bin days by suburb, street or residential address. Get the published next red, yellow and green bin dates plus kerbside large item collection week and footpath date. Does not confirm bin subscriptions or actual pickup."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.place: "brisbane"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "Brisbane City Council"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://data.brisbane.qld.gov.au/api/explore/v2.1/catalog/datasets/bin-collection-calendar"
  thecolab.allowed_domains: "data.brisbane.qld.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Brisbane bin days

Use `scripts/cli.py` from this folder. Start with a suburb for kerbside dates.
Add an exact street with its council abbreviation (ST, RD, etc.), then
`--number` with the house number and any letter suffix. Add `--unit` for one
unit. Filters go to the council. Avoid sharing address details in output.

```bash
python3 scripts/cli.py --suburb Toowong
python3 scripts/cli.py --suburb 'New Farm' --street 'Brunswick St' --json
```

- Each result is one distinct calendar with a count of matching property
  records. Without a unit the query includes all units at that number.
  If multiple schedules match, show the alternatives and narrow the address
  before assigning any to an individual property.
- Report dates exactly in Brisbane time (AEST, UTC+10 year round).
  Red, yellow and green dates can include today. The calendar does not
  confirm service eligibility or whether a collection has already happened.
- Large items have an earliest footpath date and a collection **week**
  starting date. Check `week_start_before_today`. An earlier week can remain
  on the calendar. Do not present it as a new pickup. Null means unknown.
- Missing or stale regular dates, a truncated response and unknown addresses
  give errors. See `references/source-notes.md` for freshness and grouping.

[Bin Collection Calendar](https://data.brisbane.qld.gov.au/explore/dataset/bin-collection-calendar/),
© Brisbane City Council 2026, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Credit the council and indicate grouping, filtering and date labels.
robots.txt disallows automated access to this path; check that your use is allowed.

Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for a live street.
