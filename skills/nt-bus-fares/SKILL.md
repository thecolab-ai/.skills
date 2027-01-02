---
name: nt-bus-fares
description: "Read Northern Territory public bus fares in Australia for Darwin, Palmerston, Alice Springs and rural connections. Includes announced start date, transfer period, free and paying passenger groups, payment options, missed taps, switching devices and group travel. No eligibility decisions or trip pricing."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "nt"
  thecolab.category: "transport"
  thecolab.source_owner: "Northern Territory Government"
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
  thecolab.source_url: "https://nt.gov.au/driving/public-transport-cycling/public-buses/fares"
  thecolab.allowed_domains: "nt.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Northern Territory public bus fare announcement

Run from the skill folder with Python 3.10+ and network access.

```sh
python3 scripts/cli.py
python3 scripts/cli.py --json
```

- Give the announced start date and last free service date together
  with the fare in Australian dollars and the transfer period in hours.
  Use NT local dates (ACST, UTC+09:30 year-round). Quote the page as
  an announcement. Actual operation is unconfirmed.
- Read `free` and `paying` passenger groups with the accompanying
  conditions, including proof requirements. Keep payment methods
  separate. Use `meta.conditions.tap` for switching devices, `missed_tap`
  for missed tap-offs and `compliance` for tap exemptions. Include payment
  exceptions and group rules when relevant.
  No personal eligibility decisions, expense calculations or tap history.
- Give the page URL, page modification date, age in days, retrieval
  time in UTC and entry count. If partial, identify the skipped entries
  or conditions. Missing categories remain unknown. Access challenges
  can occur on some networks. Exit 2 indicates invalid arguments, 4
  access restrictions, 5 network failure and 6 an unverifiable page.

The [NT Government copyright statement](https://nt.gov.au/page/copyright-disclaimer-and-privacy)
restricts reuse to permitted fair dealing for private study, research,
criticism or review, or express Creative Commons terms. No open licence
identified for this page. No general commercial reuse. MIT covers code.
See [source notes](references/source-notes.md).

The NT Government’s robots.txt permits the public pages used here and excludes paths such as `/_media` and `/search`.
