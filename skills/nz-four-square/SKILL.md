---
name: nz-four-square
description: "Find New Zealand Four Square supermarkets by name, suburb, region or postcode and look up a branch's street address, phone and published seven-day opening hours including listed holiday exceptions. No prices, stock, live open status or full holiday calendar."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "food-and-fuel"
  thecolab.source_owner: "Foodstuffs (N.Z.) Limited"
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
  thecolab.source_url: "https://www.foursquare.co.nz/store-finder"
  thecolab.allowed_domains: "www.foursquare.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "degraded"
  thecolab.maintainer: "@adam91holt"
---

# Four Square NZ store finder

Run from the skill folder. No login or key required.

```bash
python3 scripts/cli.py search mangonui --json
python3 scripts/cli.py hours bluff --json
python3 scripts/cli.py hours wellsford
```

Search checks the name, address, region slug and branch ID for a substring,
ignoring case and macrons. Use the exact returned ID for `hours`. Both commands
support `--json`. A missing match gives an error. The directory is a single
page checked against its regional index. Counts cover only the listed branches.

`hours` returns a null `phone` when the branch has no telephone link.
Quote each label and time as shown, in Pacific/Auckland time. The branch table
can replace weekdays with holiday names. It has no publication date or calendar
dates (`update_date` is null). Keep the warning, especially if the weekday
sequence disagrees with NZ time. Never infer live opening status, holiday
trading from a normal weekday, or a recurring schedule. Retrieval time is UTC.
If the source reports the known inconsistent Christmas table, `hours` returns
exit code 6 with the branch page link and no hours. Check with the store.

[Foodstuffs website terms](https://www.foursquare.co.nz/about/terms-and-conditions)
describe services intended for people in New Zealand. Foodstuffs owns or is
authorised to use the content. All rights reserved. Section 5 requires express
permission for infringing uses such as copying, modifying or reposting content.
No open reuse licence is stated. Fixtures retain trimmed page structure with
synthetic branch data.

See [source notes](references/source-notes.md) for directory and table checks.
