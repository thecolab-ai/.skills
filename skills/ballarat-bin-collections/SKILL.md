---
name: ballarat-bin-collections
description: "Look up the next bin collection dates for a street or address in Ballarat, Victoria, Australia. Returns general waste, recycling, green waste and glass dates from the council schedule. Excludes holiday and disruption changes."
license: MIT
compatibility: "Requires Python 3.10+, Australia/Melbourne zone data and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "vic"
  thecolab.place: "ballarat"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "City of Ballarat"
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
  thecolab.source_url: "https://data.ballarat.vic.gov.au/explore/dataset/waste-collection-days/"
  thecolab.allowed_domains: "data.ballarat.vic.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Ballarat bin collections

**Scheduled dates only.** City of Ballarat excludes public holiday and disruption
changes from this daily feed. Include that caveat and link to
[Council notices](https://www.ballarat.vic.gov.au/) with every answer.

```bash
python3 scripts/cli.py --street 'Doveton Crescent' --suburb 'Soldiers Hill'
python3 scripts/cli.py --street 'Ballarat–Carngham Road' --suburb Alfredton --json
python3 scripts/cli.py --street 'Lydiard Street North' --suburb 'Soldiers Hill' --json
```

- Give both names in full. Case, macrons, curly quotes and dash styles
  are folded for comparison. The council receives the street and suburb.
  Optional `--number` matches the first address line locally. Use the exact
  street number, letter suffix, unit/number or range. Spaces around the
  slash or dash are optional. A range only matches the whole listed range.
  Addresses with additional building or shop labels may not match.
- Without a number, report distinct schedules and their property counts.
  Never assign one street summary to a specific home. No match means
  service unknown. Multiple matches are kept. Property IDs and individual
  addresses are omitted.
- `nextwaste` is general waste, `nextrecycle` recycling, `nextgreen` green
  waste and `next_glass` glass. Null means unknown. A date for today does
  not say whether a pickup has happened. Dates use Australia/Melbourne.
  `latest_data` is dataset processing time. Retrieval time is UTC.
- All pages for the street and suburb are checked. Report `street_records`,
  `matched_properties` and `schedules` separately. Only verified schedules
  count towards matched properties. When `partial` is true, report
  `skipped_count` and the one-based `skipped_positions` in the street
  listing. The CLI skips records missing a property ID, street, suburb or
  usable address line, even when filtering by number. It also skips missing,
  invalid or stale schedules. A dataset older than 36 hours carries a warning.
  If no matching schedule can be verified, the CLI reports an error.

## Access and attribution

Credit [City of Ballarat, Waste Collection Days](https://data.ballarat.vic.gov.au/explore/dataset/waste-collection-days/),
[CC BY 3.0 Australia](https://creativecommons.org/licenses/by/3.0/au/).
The skill groups dates and removes property identifiers. The fixture
substitutes fictional addresses. [robots.txt](https://data.ballarat.vic.gov.au/robots.txt)
disallows automated access to this path (`/api/`). Check that your use is allowed.
See [source notes](references/source-notes.md) for coverage and testing.
