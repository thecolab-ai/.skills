---
name: penrith-food-ratings
description: "Look up Penrith City Council Scores on Doors food inspection ratings in NSW, Australia by business name, address or suburb. Returns listed stars, inspection dates and expiry dates. No current safety assessment or complete register of businesses."
license: MIT
compatibility: "Requires Python 3.10+, Australia/Sydney timezone data and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.place: "penrith"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Penrith City Council"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.penrithcity.nsw.gov.au/services/health-safety/food-safety/scores-on-doors"
  thecolab.allowed_domains: "www.penrithcity.nsw.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Penrith food inspection ratings

Search the [Scores on Doors directory](https://www.penrithcity.nsw.gov.au/services/health-safety/food-safety/scores-on-doors)
in western Sydney. Report the listed business, address, stars out of five,
inspection date and expiration date together. Council publishes participating
businesses with 3, 4 or 5 stars. An absent rating says nothing about a
business's safety or participation. Present conditions are unknown.

```bash
python3 skills/penrith-food-ratings/scripts/cli.py --search Subway
python3 skills/penrith-food-ratings/scripts/cli.py --search Penrith --stars 4 --json
python3 skills/penrith-food-ratings/scripts/cli.py --search Penrith --stars 4 --offset 50 --json
```

- Optional `--search` passes a name, suburb or address fragment to council.
  Use public business details only. Results must contain that text in
  the name or address, ignoring case. Optional `--stars` is an exact filter.
- Council may return candidates matching just part of the phrase.
  `meta.total` and `council_candidates` count those candidates across
  all pages. Each page contains up to 50 candidates. Report `returned`
  matches on this page, `nonmatching_count`, `paging_complete` and
  any `partial` or skipped rows. Listings can change between requests.
- Follow `meta.next_offset` with unchanged filters until null, even
  after exit 2 for no verified text match on a page. Later pages can
  contain matches. An offset beyond the end also exits 2. A page with
  unreadable rows and no match exits 6. No council candidates at all exits 0
  with no results and leaves ratings unknown.
- Council dates are read as calendar dates. `expiration_reached` includes
  the expiration day in Sydney. `record_created` is the source row's creation
  date, which need not be the latest update. Records created more than 90
  days ago or at or past expiration mark the page partial. These are
  caution flags, not council determinations. Retrieval time is UTC.

[Council disclaimer](https://www.penrithcity.nsw.gov.au/disclaimer) warns
information can be outdated or inaccurate. Council owns copyright unless
stated otherwise and prohibits commercial use except as permitted under
the Copyright Act 1968. No reuse permission is implied.
See [source notes](references/source-notes.md).
