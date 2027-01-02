---
name: nz-ballet
description: "Look up Royal New Zealand Ballet (RNZB) shows, local performance dates, times, theatres, session extras and accessibility labels by show and city in New Zealand. Excludes ticket availability and prices."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Royal New Zealand Ballet"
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
  thecolab.source_url: "https://rnzb.org.nz/"
  thecolab.allowed_domains: "rnzb.org.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Royal New Zealand Ballet performances

Use the [RNZB homepage](https://rnzb.org.nz/) to find show slugs. Read one
show at a time, optionally filtering by the exact city name. Matching ignores
case, macrons, quote styles and dash variants.

```sh
python3 skills/nz-ballet/scripts/cli.py list --json
python3 skills/nz-ballet/scripts/cli.py show don-quixote --city Wellington
python3 skills/nz-ballet/scripts/cli.py show alice-in-wonderland --city Wellington --json
```

- List dates are the advertised run. A show returns individual start times
  in Pacific/Auckland with UTC offsets. Include the venue, date, city,
  source URL and retrieval time. Flag past dates, cancellations and any
  sold-out marks. False flags never establish availability.
- Accessibility labels come from embedded session data. An empty list
  means unknown. Confirm facilities, schedule changes and tickets with RNZB.
- Keep `extras`, `activity` and `activity_details` with their session. The
  performance start can differ from a workshop, talk or other activity time.
  Report fields in `unknown` when optional details could not be read.
- Totals cover one homepage or show page before city filtering, including
  skipped entries. Report `skipped_count` and `skipped` for partial listings.
  An unreadable session could hide a city match. Such a miss exits 6. No overall
  update date or complete season guarantee. Use fresh slugs each season.

The [ticket terms](https://content.rnzb.org.nz/wp-content/uploads/2024/10/RNZB-Ticketing-Terms-and-Conditions-Reviewed-2024.pdf)
govern purchases and restrict resale and promotional use of tickets.
No open licence for listings found. Return factual details and links.
See [source notes](references/source-notes.md).

An empty listing requires an explicit zero total and a consistent page. Otherwise exit 6. Performance dates remain unknown.
