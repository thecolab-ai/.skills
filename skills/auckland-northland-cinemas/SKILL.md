---
name: auckland-northland-cinemas
description: "Look up movie sessions by film or date in Auckland at Academy, Bridgeway and The Vic, or in Northland at Cathay Kerikeri, New Zealand. Includes screening notes and sold-out flags. Excludes prices, seat availability and bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access"
metadata:
  thecolab.country: "nz"
  thecolab.region: "auckland,northland"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Academy Cinemas, Bridgeway Cinemas, The Vic and Cathay Cinemas"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://www.bridgeway.co.nz/api/movie/playing-now"
  thecolab.allowed_domains: "www.academycinemas.co.nz,www.bridgeway.co.nz,www.thevic.co.nz,www.cathaycinemas.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Independent cinemas in Auckland and Northland

Read one cinema's Playing Now list from this folder.

```bash
python3 scripts/cli.py academy --json
python3 scripts/cli.py bridgeway --film "Home Alone"
python3 scripts/cli.py vic --date 2026-12-27 --json
python3 scripts/cli.py cathay --json
```

Choose `academy` (central Auckland), `bridgeway` (Northcote Point),
`vic` (The Vic, Devonport) or `cathay` (Kerikeri). Replace the example
title and date with current listings. Combine `--film` (case-insensitive
substring) and `--date YYYY-MM-DD` to narrow results. Colons and parentheses
can be omitted, and “and” matches “&”. For other chains,
see nz-cinemas.

- Report the cinema, film link, date, start time (24-hour Pacific/Auckland,
  NZST or NZDT), runtime in minutes and any screening notes. Keep the
  cinema's classification, including TBC. Null means unknown.
- Use `directors` and `cast` for the cinema's listed credits when relevant.
  Lists may be incomplete and can differ between cinemas.
- Quote the sold-out flag as listed. False cannot establish available
  seats. Excludes prices, bookings and the separate Coming Soon list.
- Include the feed URL, UTC retrieval time, `returned` of `total` verified
  sessions and the first and last session dates. Some sessions may have
  passed. The source gives no last update time. An unlisted date or title
  leaves other screenings unknown.
- When `partial` is true, report `skipped_count` and `skipped`. Each item
  identifies one unreadable film or one session within it. This also
  applies on a search with no verified matches.

[Academy terms](https://www.academycinemas.co.nz/terms--conditions) and
[The Vic terms](https://www.thevic.co.nz/terms-and-conditions-of-online-ticket-sales-and-entry)
cover ticket sales and entry. [Bridgeway terms](https://www.bridgeway.co.nz/terms--conditions)
cover purchases and restrict commercial or promotional ticket resale.
No separate listing terms found for [Cathay](https://www.cathaycinemas.co.nz/).
No open licence found for the schedules. Check permission before reuse.
See [source notes](references/source-notes.md).
