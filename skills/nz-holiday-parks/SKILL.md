---
name: nz-holiday-parks
description: "Search New Zealand holiday park listings by URL name and check a park’s advertised starting price per night, address, published open hours, camping and cabin types, and facilities such as dump stations or pets by arrangement. Holiday Parks New Zealand listings only, without date-specific quotes, availability or bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "travel-and-tourism"
  thecolab.source_owner: "Holiday Parks New Zealand"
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
  thecolab.source_url: "https://holidayparks.co.nz/find-a-holiday-park/"
  thecolab.allowed_domains: "holidayparks.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ holiday parks

Find candidate park URLs, then read one listing using the exact slug.
Add `--json` to either command for structured output.

```bash
python3 skills/nz-holiday-parks/scripts/cli.py list Rotorua --json
python3 skills/nz-holiday-parks/scripts/cli.py get rotorua-thermal-holiday-park
python3 skills/nz-holiday-parks/scripts/cli.py get tasman-holiday-parks-christchurch --json
```

- `list` searches URL slugs from the [directory](https://holidayparks.co.nz/find-a-holiday-park/)
  ignoring case and macrons, with spaces matching hyphens. `TOP10` and
  `TOP 10` match both spellings. Omit the query
  for the whole operator sitemap. Place names can be absent from URLs.
  Results are limited to indexed operators, with no geographic search.
  Report `meta.skipped_count` and the positions, slugs where available and
  reasons in `meta.skipped` for a partial list. A miss in a partial list exits 6.
- `get` returns the park's address, location and Park Features labels,
  including accommodation types where listed. `open_hours` preserves the
  published Open Hours text when available. If an hours panel cannot be read,
  report the skipped field and reason in `meta.skipped` with the remaining
  listing details. Published hours give no live status or
  guaranteed check-in times. Retain qualifications like
  “by arrangement”. When the panel is absent, `features` is empty and
  `feature_count` is null. An unlisted facility is unknown. A park feature does
  not guarantee access from every unit or campsite.
- Quote `advertised_from` exactly as a starting price per night. The page
  uses a dollar sign without a currency code. Null means missing or zero.
  The listing establishes no dates, occupancy, applicable unit, inclusions
  or bookable rate. Availability and price validity are unknown.
- `page_modified` is the source timestamp with offset. `meta.latest_data`
  is the latest page modification among the matches. Retrieval is UTC.
  `meta.total` counts all sitemap URLs for list or one detail page for get.
- © Holiday Parks New Zealand. The site links to
  [booking conditions](https://holidayparks.co.nz/booking-terms-conditions/)
  and a [privacy policy](https://holidayparks.co.nz/privacy-policy/).
  No open reuse licence was identified. See `references/source-notes.md`.
