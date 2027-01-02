---
name: new-plymouth-events
description: "Find New Plymouth, New Zealand concerts, theatre and sports events listed by New Plymouth Event Venues at TSB Showplace, TSB Stadium, Bowl of Brooklands and Stadium Taranaki. Includes event dates and official links. Excludes individual performance times, ticket availability and bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "taranaki"
  thecolab.place: "new-plymouth"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "New Plymouth District Council"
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
  thecolab.source_url: "https://npeventvenues.nz/Whats-On"
  thecolab.allowed_domains: "npeventvenues.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# New Plymouth Events

Use the [New Plymouth Event Venues calendar](https://npeventvenues.nz/Whats-On)
to look up advertised events at council venues in Taranaki.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --venue "Stadium Taranaki"
```

The optional exact venue tag is one of Stadium Taranaki, Bowl of Brooklands,
TSB Showplace or TSB Stadium. Filters exclude untagged listings. Report
`meta.unknown_venues` with filtered answers. No match means no matching
tag was found and does not establish that the venue has no events.

Return the listed title, source link and local calendar dates (Pacific/Auckland).
`date` is the first printed date. A non-null `last_listed_date` is the other
end of a range. A range or “Regular Event” tag does not specify session times
or imply a performance on each day. The listing may change or include older
events. The page has no stated update timestamp. Preserve the retrieval time
and counts of pages, listings and returned matches.

The CLI reads up to six pages sequentially and fails on incomplete paging,
an empty or entirely past calendar, or conflicting dates. Exit 2 indicates
bad input or no match, 4 blocked or rate limited, 5 network failure, 6 missing
or unexpected content. Never report failures as an empty programme.

The [publisher's footer](https://npeventvenues.nz/Whats-On) states © New
Plymouth District Council. No open licence is stated for these listings.
Link to the originals. The repository licence applies to the code.
See [source notes](references/source-notes.md) for parsing and paging limits.
