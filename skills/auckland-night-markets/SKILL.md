---
name: auckland-night-markets
description: "Look up Auckland Night Markets in Auckland, New Zealand by weekday or venue, with weekly opening hours and published food, general, promotional and game stall fees. Excludes other cities, live opening checks and stall bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "auckland"
  thecolab.place: "auckland"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Auckland Night Markets"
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
  thecolab.source_url: "https://www.aucklandnightmarkets.co.nz/locations"
  thecolab.allowed_domains: "www.aucklandnightmarkets.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Auckland Night Markets

From this folder, list the Auckland section of
[Locations](https://www.aucklandnightmarkets.co.nz/locations) joined to
[Stallholder Pricing](https://www.aucklandnightmarkets.co.nz/pricing).
Supply a full weekday or three-letter abbreviation and/or part of a venue
name (case and macron insensitive).

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --day Wednesday
python3 scripts/cli.py "North Harbour" --json
```

- Report the weekly venue and hours as listed, in Pacific/Auckland time.
  “Late” gives no specific closing time. The operator does not date these
  lists. Keep the UTC fetch times and warnings. Check holiday changes and
  cancellations directly. The skill cannot tell if a market is open tonight.
- Food and general stall amounts are **starting prices in NZD per market
  day, excluding GST**. Keep the plus sign and any FULL or POA label.
  Include `fee_terms` when quoting. A listed price does not confirm a space.
  `meta.other_stall_fees` holds separately posted promotional and game
  stall terms when present. These are page-wide. No applications or payments.
- Report `partial`, `skipped_count` and `skipped` if individual listings
  cannot be paired or read. A miss with partial coverage exits 6.
- `meta.total` counts matches and `listed` counts all Auckland listings.
  Both pages are checked before filtering. The broad description on
  [About Us](https://www.aucklandnightmarkets.co.nz/about-us) and the
  [homepage](https://www.aucklandnightmarkets.co.nz/) can differ from the
  detailed lists. See [source notes](references/source-notes.md).

© Auckland Night Markets. The linked pages carry a copyright notice. No
website reuse licence or commercial-use grant was found in the navigation
or [page sitemap](https://www.aucklandnightmarkets.co.nz/pages-sitemap.xml).
Attribute and link to the operator. Seek permission for republication or
commercial reuse. MIT covers the code.

An empty weekday list with no corresponding Auckland fees returns a warning
even if all seven lists are empty. A missing weekday list or a fee for
an explicitly empty day exits 6. Confirm the schedule with the operator.
