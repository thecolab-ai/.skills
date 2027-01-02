---
name: auckland-pumphouse-theatre
description: "Search the PumpHouse Theatre programme in Takapuna, Auckland, New Zealand for shows, workshops and notices by title or subtitle. Read dates, venue, runtime, age notes, ticket prices and fee wording. No bookings, final cost or seat availability."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "auckland"
  thecolab.place: "auckland"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "The PumpHouse Theatre"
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
  thecolab.source_url: "https://pumphouse.co.nz/whats-on/"
  thecolab.allowed_domains: "pumphouse.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# The PumpHouse Theatre, Takapuna

Read the [programme](https://pumphouse.co.nz/whats-on/) from this folder.
Leave at least ten seconds between requests. A show lookup waits between
the listing and the detail request.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --title Shakespeare --json
python3 scripts/cli.py --show love-letters --json
```

- Search titles and subtitles by fragment, ignoring case, accents, quote marks
  and dash style. A season may name individual plays only in its subtitle.
  Use a current `show` identifier
  for details. Cards linking to notices outside the show directory have
  a null identifier. A missing match with unreadable cards exits 6.
- Report the title, printed date range and any closure wording. A season
  does not imply daily performances. `ended` means the last listed date is
  past in Pacific/Auckland time. Local show times follow that zone. Retain
  the year from the listing alongside any times printed without a year.
- Quote the dates and times, venue and NZD price lines with all qualifiers,
  discounts, group restrictions and extra charges. Some pages give a season
  only. Missing fees are unknown. Check the linked page for exceptions in
  the description. Never infer eligibility, ticket stock or final cost.
- Include links, page dates, UTC retrieval times, counts and skipped cards,
  performances or price rows. Preserve runtime qualifiers, age recommendations,
  workshop age notes and any indoor exceptions to an outdoor venue.
  Report warnings and partial coverage. A conflicting preview date or child
  age limit needs confirmation. The page edit date can be years older than
  current listings. Freshness and completeness beyond this page are unknown.

The [terms page](https://pumphouse.co.nz/terms/) links ticket sales, privacy,
gift voucher and venue policies. No general reuse licence or commercial
permission was found. Attribute The PumpHouse Theatre, link to the original
and check permission before reuse. The MIT licence covers the code.
See [source notes](references/source-notes.md).

A blank show grid exits 6. It cannot confirm whether any shows are scheduled.
