---
name: kaikoura-whale-watch
description: "Check New Zealand Whale Watch Kaikōura Ocean Cabin and VIP Captain's Cabin adult and child fares, dates, age and discount notes, general tour times, duration and check-in. No live sailing status, sightings, bookings or availability."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "canterbury"
  thecolab.place: "kaikoura"
  thecolab.category: "travel-and-tourism"
  thecolab.source_owner: "Whale Watch Kaikōura"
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
  thecolab.source_url: "https://whalewatch.co.nz/our-tours/faqs/"
  thecolab.allowed_domains: "whalewatch.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Whale Watch Kaikōura

Run in the skill directory. No sign-in required.

```bash
python3 scripts/cli.py ocean
python3 scripts/cli.py vip --json
python3 scripts/cli.py "Captain’s Cabin"
```

Reads every entry in the selected passenger cabin fare table in NZD.
Keep conditions with fares, including child ages, minimum age and
discount exceptions. No charter, combo or discounted price lookup.
`latest_data` and `faq_price_from` are the FAQ rate start for
`faq_passenger` only. Ocean child pricing has no separate start date.
`valid_to` applies to the whole selected cabin table. If the intact table
has only a header, `meta.partial` flags unknown fares. Keep verified FAQ
times and conditions separate from prices.

`meta.fare_notes` includes the FAQ's fee, cancellation and no-whale
refund wording when present. Conflicting refund percentages leave that
note unknown. VIP also includes the food pack conditions for advance
bookings, food allergy notification and late upgrades. Missing notes are unknown.
Report `skipped_count`, passenger names and `missing_passengers` on
partial tables. Never substitute the FAQ adult price for a missing fare.

Return the [FAQ](https://whalewatch.co.nz/our-tours/faqs/) operating
days, full timing note, main office and duration together. Preserve
the source's unusual time notation and November–March qualifier.
Their exact seasonal scope is unclear. Times are local to
Pacific/Auckland. The FAQ distinguishes departure from check-in.
No daily status, seat inventory, sightings, or confirmed departures.
The site gives no update time. Retrieval time is UTC.

[Tour terms](https://whalewatch.co.nz/our-tours/our-tour-terms-and-conditions/)
state that check-in deadlines apply and late arrival may forfeit the
fare. Rates may change without notice. Copyright Whale Watch Kaikoura.
No open licence or commercial reuse grant found. MIT covers the code.
See [source notes](references/source-notes.md).
