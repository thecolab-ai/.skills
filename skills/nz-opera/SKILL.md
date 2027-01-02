---
name: nz-opera
description: "Read New Zealand Opera (NZ Opera) shows, local dates, time labels, venues, running times and language from What’s On and public production pages. Includes past listings. Excludes school tours, ticket prices and availability."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "New Zealand Opera"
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
  thecolab.source_url: "https://nzopera.com/whats-on/"
  thecolab.allowed_domains: "nzopera.com"
  thecolab.last_verified: "2026-12-26"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ Opera dates and venues

Read [What’s On](https://nzopera.com/whats-on/) to find a production slug.
Use the exact slug or a unique full title to look up a production’s public
performance sidebar. Titles ignore case, accents, quotes and dash variants.
If several titles match, use a listed slug to select the season.

```sh
python3 skills/nz-opera/scripts/cli.py list --json
python3 skills/nz-opera/scripts/cli.py show la-traviata
python3 skills/nz-opera/scripts/cli.py show "La traviata"
python3 skills/nz-opera/scripts/cli.py show fee-fi-fo-fum
python3 skills/nz-opera/scripts/cli.py show opera-in-the-park
```

- Both commands accept `--json`. Count productions on the single index
  page or individual dated slots for one show. A title may recur in a
  different year. Keep the slug and use fresh links each season.
- **Index dates can omit performances.** Check the show before quoting
  dates. Include any conflict with the advertised range. Flag past dates.
  Listings have no known update date or completeness guarantee.
- On `show`, give `meta.production.duration` and `language` where listed,
  including interval and surtitle notes. Null means unknown.
  Report skipped cards, venue groups or date labels from `meta.warning`.
- Give city, venue, date, original time label (Pacific/Auckland), source
  links and UTC retrieval time. Where the sidebar gives just weekday,
  day and month, `year_from_index` flags the index year. Times may be
  ranges. No school tours, ticket sales, availability or cancellation checks.

© New Zealand Opera. [Terms and conditions](https://nzopera.com/terms-and-conditions/)
cover sales, concessions and returns. No open licence for listings found.
Use factual details with links. See [source notes](references/source-notes.md).

NZ Opera’s robots.txt excludes /search/ but allows the listings and production pages.

Blank, missing or incomplete production grids exit 6. Performance dates remain unknown. A missed slug on a populated index exits 2.
