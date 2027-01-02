---
name: hawea-campsite-rates
description: "Look up Lake Hāwea, New Zealand seasonal camping prices at The Camp. Compare powered and unpowered sites, included guests, extra adults, children, card surcharge and site restrictions. No calculated totals, bookings or availability."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "otago"
  thecolab.place: "lake-hawea"
  thecolab.category: "travel-and-tourism"
  thecolab.source_owner: "The Camp, Lake Hawea Holiday Park"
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
  thecolab.source_url: "https://thecamp.co.nz/accommodation/powered-sites/"
  thecolab.allowed_domains: "thecamp.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# The Camp at Lake Hāwea

Compare all published seasons on the [powered](https://thecamp.co.nz/accommodation/powered-sites/) and [unpowered](https://thecamp.co.nz/accommodation/tent-sites/) site pages. Run from this skill directory.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py
```

Return each season label with its base nightly amount, included guests,
extra adult and child prices, under-five wording and site rules. Use
`facilities` for published access and laundry charges. Access alone
does not establish that laundry is free. Keep
“people” and “adults” distinct. The park uses $ and NZD is assumed from
its location. GST and applicable years are unknown. Do not assign a date
to “after Waitangi Day” or substitute the shorter deposit period.

Include the page edits, UTC retrieval time, warnings, partial flag and
skipped seasons. [Terms](https://thecamp.co.nz/terms-conditions/) allow
prices to change without notice. Include the card surcharge, possible
minimum stays and powered site rule under summer rebooking. No booking
deadlines, deposits, cancellations, availability, combined prices or
eligibility decisions. No open licence identified. © The Camp, Lake Hawea
Holiday Park.

See `references/source-notes.md`, `scripts/test_contract.py` for offline checks
and `scripts/smoke_test.py` for a live check.
