---
name: alice-springs-araluen
description: "Search Araluen Arts Centre listings in Alice Springs, Northern Territory, Australia. Read dates, times and price conditions for a film, exhibition or performance including school sessions. No bookings, seat availability or live opening status."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "nt"
  thecolab.place: "alice-springs"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Araluen Arts Centre"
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
  thecolab.source_url: "https://araluenartscentre.nt.gov.au/whats-on"
  thecolab.allowed_domains: "araluenartscentre.nt.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Araluen Arts Centre

Search [What's on in Alice Springs](https://araluenartscentre.nt.gov.au/whats-on) from this directory using Python 3.10+ and network access.

```bash
python3 scripts/cli.py --find 'green sheep' --json
python3 scripts/cli.py --event where-green-sheep-10am-school-session
python3 scripts/cli.py --event holding-country-araluen-art-collection --json
```

With no arguments, read the full venue grid. Search title or genre by substring. Matching ignores case, accents and quotes, and treats dashes, brackets, question marks and genre separators as spaces. A search consisting only of separators such as `?`, `/` or `|` matches that punctuation literally. The grid includes memberships and can retain past events. Its day and month labels omit the year. Use the exact slug from the grid with `--event` for full dates before quoting when an event takes place. Do not use a film's release year as its screening year.

Times are local ACST (Australia/Darwin, UTC+09:30 all year). The ended flag compares the final calendar date to today's date only. A span can include closures. Quote the venue's times and conditions including seasonal hours and deadlines. Preserve AUD price labels, session restrictions and fees. A missing field is unknown. The detail command reads the Dates, Times, Prices and Location fields plus listed Rating, Seating, Payment, Booking Fee, Ticketing Policy, Warning, Accessibility, Relaxed Performance and Social Story information. Report icon labels as published. Check the original for other conditions and changes.

Cite the event URL, published dates and UTC retrieval time. The page update date is unknown. Report listed and returned counts and any skipped entries if partial. A miss with skipped events is unverifiable.

© Northern Territory Government. The [centre's terms](https://araluenartscentre.nt.gov.au/terms-conditions) link to membership and promotion rules. No open licence or commercial reuse grant identified. Check permission before reuse. See [source notes](references/source-notes.md).

The centre’s robots.txt asks for ten seconds between requests, including separate runs.
