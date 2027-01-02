---
name: nz-private-flight-arrivals
description: "List the New Zealand airports where Customs says international private jets, charter and other non-scheduled flights can arrive, being both a Customs Place and an MPI Place of First Arrival, and check whether a named airport is on that list. Does not cover airline flight times, the forms, notice periods or fees for private flights, landing permission, or yachts and ships."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "transport"
  thecolab.source_owner: "New Zealand Customs Service"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.customs.govt.nz/travel-to-and-from-new-zealand/travel-by-air/private-and-non-scheduled-flights"
  thecolab.allowed_domains: "www.customs.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ private flight arrivals

Reads the airport list on the Customs page
[Private and non-scheduled flights](https://www.customs.govt.nz/travel-to-and-from-new-zealand/travel-by-air/private-and-non-scheduled-flights).
Run from this skill's folder. Python 3.10+, no key.

```bash
python3 scripts/cli.py airports --json
python3 scripts/cli.py find Queenstown
python3 scripts/cli.py find Tauranga --json
```

`find` takes a name, or the IATA or ICAO code of an airport on the list.

## Reading the answer

- A listed airport has both statuses. `meta.list_introduction` is the sentence that says so.
- An empty answer from `find` means only that the airport is not on this list. Do not call it closed or
  prohibited. Quote `meta.other_airports`: such a flight first needs permission from Customs, MPI or both.
- Do not tell anyone that a particular flight may land. Working hours, notice and documents also
  matter, and those are on the page.
- Quote the page's own date, `meta.latest_data`. The skill warns when it is more than two years old.
- If `meta.partial` is true, an entry in the list did not read as an airport. `meta.skipped` names it.

## Terms

[CC BY 4.0](https://www.customs.govt.nz/about-us/about-this-website/copyright), credit the New Zealand Customs
Service. The page is general information, not legal advice.

Page details are in `references/source-notes.md`. Checks: `scripts/test_contract.py` (offline) and
`scripts/smoke_test.py` (live).
