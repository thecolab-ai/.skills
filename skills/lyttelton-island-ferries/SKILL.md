---
name: lyttelton-island-ferries
description: "Look up Black Cat Cruises ferry fares, published sailings, crossing times, wharf access and parking for Lyttelton, New Zealand to Quail Island (Ōtamahua) or Ripapa Island, including seasonal times and special dates. No Diamond Harbour services, availability or bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "canterbury"
  thecolab.place: "christchurch"
  thecolab.category: "transport"
  thecolab.source_owner: "Black Cat Cruises"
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
  thecolab.source_url: "https://www.blackcat.co.nz/islands/quail-island-adventures/"
  thecolab.allowed_domains: "www.blackcat.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Lyttelton island ferries

Read the public Schedule & Pricing panel on the Black Cat Cruises
[Quail](https://www.blackcat.co.nz/islands/quail-island-adventures/) or
[Ripapa](https://www.blackcat.co.nz/islands/ripapa-island/) page.
Run from the skill folder.

```sh
python3 scripts/cli.py quail
python3 scripts/cli.py ripapa --json
```

- Both commands accept `--json`. The island can also be `Ōtamahua`,
  `Otamahua`, `"Quail Island"` or `"Ripapa Island"`.
  Quote fares in NZD with passenger labels.
  Only Family Return specifies a return fare. Do not double prices or
  assume a family size. Availability and cancellations are unknown.
- Keep seasonal and overnight exceptions with the departure text.
  Times are local to Lyttelton (Pacific/Auckland, NZST or NZDT).
  Quail lists alternative afternoon returns without explaining the choice.
- Ripapa dates may include past trips. Extra departures may be date-specific.
  Keep the introductory `duration_note`, schedule notices and morning
  `trip_faq` separate. They disagree about time ashore and crossing time.
  No return time for an individual sailing is verified.
- Attribute wharf access and parking details to the operator's FAQs.
  Parking time and check-in time are separate. If `meta.skipped_count`
  is positive, name the omitted items from `meta.skipped` as unverified.
- Report the source link, page revision, UTC retrieval time, notices and
  warnings. This reads the published timetable only. School trips and
  the booking calendar are outside scope.

Black Cat Cruises’ [terms](https://www.blackcat.co.nz/terms-conditions/)
cover prices, exchange rates and carriage. The site claims copyright.
No open licence was identified. Check permission for reuse. See
[source notes](references/source-notes.md).
