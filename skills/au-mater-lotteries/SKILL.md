---
name: au-mater-lotteries
description: "Check a specific Australian Mater Prize Home, Cars for Cancer or Dollar Dream Ticket draw. Read the main winning number when published, bonus prize dates and winner counts. No ticket checking, winner identities, entries or purchases."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Mater Foundation"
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
  thecolab.pack: "au-commercial-web"
  thecolab.source_url: "https://www.materlotteries.com.au/winners"
  thecolab.allowed_domains: "www.materlotteries.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Mater Lotteries results

Choose a series and the draw number from [Mater's listings](https://www.materlotteries.com.au/winners).
Use `home` for Mater Prize Home, `cars` for Cars for Cancer or `dollar`
for Dollar Dream Ticket. Run from this directory.

```sh
python3 scripts/cli.py --game home --draw 327 --json
python3 scripts/cli.py --game cars --draw 131
python3 scripts/cli.py --game dollar --draw 1 --json
```

- Report the series, draw number, draw date and `main_result`. Only a
  verified main card supplies `winning_number`. Preserve its digits.
  Other rows are bonus prizes, with date, title and winner count.
  Winner identities, locations and bonus numbers are omitted.
- An open draw can have no published prizes yet. Report this only when
  the draw details, prize list and counts agree. The main result remains unknown.
- The printed draw date can be scheduled, even when labelled “Drawn”.
  A page can list bonus results before the main result. If the main
  result is unverified or absent, say it is unknown. A missing number
  says nothing about a particular ticket. No claims, entries or purchases.
- Keep printed prize descriptions. Assume dollars are AUD and dates
  follow the Queensland calendar (Australia/Brisbane). The operator
  supplies no page update time. `latest_data` is the latest date among
  readable results. Publication can lag. Report the warning when a
  printed bonus date falls after the main draw. Keep both dates.
- Cite the draw URL and UTC retrieval time. Give the returned and total
  prize card counts and any skips. One prize card may list multiple
  winners. A partial response omits unverifiable cards. Exit 2 means
  invalid input, 4 blocked or limited, 5 network failure and 6 missing
  or unverifiable draw information.

Mater Foundation's [terms](https://www.materlotteries.com.au/about/terms-and-conditions)
limit information to personal, non-commercial use. They require attribution
and restrict alteration and reproduction without prior written permission,
subject to the stated exceptions. See [source notes](references/source-notes.md).
