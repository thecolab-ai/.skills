---
name: christchurch-isaac-theatre
description: "Find upcoming shows at the Isaac Theatre Royal in Christchurch, New Zealand by month, title or category, including venues, advertised date ranges, notices and event links. No session times or ticket availability."
license: MIT
compatibility: "Requires Python 3.10+, Pacific/Auckland zone data and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "canterbury"
  thecolab.place: "christchurch"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Isaac Theatre Royal"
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
  thecolab.source_url: "https://isaactheatreroyal.co.nz/whats-on-isaac-theatre-royal"
  thecolab.allowed_domains: "isaactheatreroyal.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Isaac Theatre Royal programme

Use the [Christchurch programme](https://isaactheatreroyal.co.nz/whats-on-isaac-theatre-royal)
to look up advertised shows and tours. Run from this skill directory.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --month 2027-05
python3 scripts/cli.py --category ballet --json
python3 scripts/cli.py --search "world buskers" --json
```

With no filters, return all runs ending today or later in Pacific/Auckland.
Combine `--month YYYY-MM` (any overlap with the advertised span), `--search`
(text in a title or subtitle) and `--category` (text in the theatre’s category
tag). Searches ignore case, accents, quote style and dash style. Titles and
subtitles match both “&” and “and”. Category tags can group several genres,
such as dance and ballet. Dates within a span may have no performances.

Quote the printed date, venue, any text badge and event link. The month filter uses
the listing's machine-readable calendar dates. Surface any `date_warning` alongside
the printed date and verify discrepancies with the theatre. No session times,
prices, image-only notices, bookings or seat availability are checked.

JSON includes the source URL, UTC retrieval time, local date, listed, expired,
skipped, upcoming (`total`) and returned counts. The programme has no known update
timestamp. It is a single page. Report partial results and skipped listings.
Exit 2 means invalid input or no match, 4 blocked or rate limited, 5 unavailable,
and 6 unrecognised, incomplete or expired programme with no verified answer.

The theatre's [terms of use](https://isaactheatreroyal.co.nz/terms-of-use)
allow personal, non-commercial browsing only. Modifying, copying or distributing
site content requires prior written consent. The code licence does not cover site content.

See [source notes](references/source-notes.md) for parsing details.
