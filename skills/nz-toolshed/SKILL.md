---
name: nz-toolshed
description: "Check The ToolShed New Zealand public holiday opening hours, observed days, provincial anniversary closures and named store exceptions. Excludes ordinary weekly hours, prices and stock."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "The ToolShed"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://www.thetoolshed.co.nz/page/12/the-toolshed-store-locations"
  thecolab.allowed_domains: "www.thetoolshed.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# The ToolShed holiday trading hours

From the skill folder, run with Python 3.10+ and public internet access.

```bash
python3 scripts/cli.py Boxing
python3 scripts/cli.py Auckland --year 2027 --json
python3 scripts/cli.py Anzac --json
```

Omit filters for the full single-page table. A query matches part of the holiday
label including any inline store exceptions, ignoring case and macrons. Store
queries only find explicit mentions in row labels. They miss general national
rows and section-wide notices. Filter by holiday to check a branch on that day.
An unknown year or no matches returns an error.

- Keep the label, notice and any `closed_in_red` stores together with the hours.
  Specific exceptions override the general row. “Regular Store Hours” gives no
  specific times. Blank hours on a no-stores row are unknown.
- Show the printed local date and year, Pacific/Auckland time (NZST or NZDT),
  source URL and retrieval time. Observed dates have separate rows. When
  `warning` is set, the weekday conflicts with the date. Report the conflict,
  leave the date unconfirmed and refer to the branch.
- The table has no publication date and may cover only part of each year.
  Missing rows give no evidence of opening or closure.

[The ToolShed terms](https://www.thetoolshed.co.nz/page/2/the-toolshed-terms-and-conditions-of-trade)
limit use to personal purposes and prohibit public or commercial use of
Web Store material. Copyright belongs to The ToolShed. The code licence
does not extend to the data.

See `references/source-notes.md` and `scripts/provenance.py` for source and
output details. `scripts/test_contract.py` runs offline and
`scripts/smoke_test.py` checks the fixture and live table.
