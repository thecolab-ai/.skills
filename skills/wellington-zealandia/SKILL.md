---
name: wellington-zealandia
description: "Read Zealandia Te Māra a Tāne visitor information for Wellington, New Zealand. Returns track notices, opening hours, last entry, general admission prices and free shuttle departures. Personal non-commercial use only. No bookings, trip planning or live safety assessment."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "wellington"
  thecolab.place: "wellington"
  thecolab.category: "travel-and-tourism"
  thecolab.source_owner: "Karori Sanctuary Trust"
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
  thecolab.source_url: "https://www.visitzealandia.com/visit/plan-your-visit/"
  thecolab.allowed_domains: "www.visitzealandia.com"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Wellington Zealandia

Use `scripts/cli.py` only for bounded public read-only pages. Do not add account,
cart, checkout, booking, or payment flows. Read `references/source-notes.md` and
verify parsers with fixtures before running `scripts/smoke_test.py`.

Return data with the provenance envelope from `scripts/provenance.py`: source
URL, publisher, retrieval time, known data licence and source-stated latest data.
See `references/source-notes.md` for errors and optional spatial output.
Read one page from [Zealandia in Wellington](https://www.visitzealandia.com/visit/plan-your-visit/)
per command. Use only for personal non-commercial lookups.

```bash
python3 scripts/cli.py tracks --json
python3 scripts/cli.py admission --json
python3 scripts/cli.py shuttle --json
python3 scripts/cli.py hours
```

- Keep the track groups and labels as published, including the catch-all
  row. The site says it updates daily but gives no observation date.
  Never infer that an unlisted track is open or that a route is safe.
- General admission is in NZD. Preserve both visitor columns, the source's
  definitions and ticket validity. Do not decide visitor eligibility.
- Each shuttle column is an independent list of departures. A dash gives
  no departure. Report each direction's note and the priority seating rule.
  Availability is unknown. The lists cannot be paired as connecting trips.
- Quote ordinary opening days and exceptions, last entry, café and kitchen
  times separately. All times are Pacific/Auckland local time. No special
  opening on a specific date is confirmed.
- Report source URL, unknown source date and UTC retrieval time. JSON totals
  count rows or directions on a single page. Exit 2 means invalid input,
  4 blocked or rate limited, 5 network failure and 6 changed or incomplete data.

[Karori Sanctuary Trust terms](https://www.visitzealandia.com/terms-and-conditions/)
limit use to personal, non-commercial purposes. Other reproduction requires
prior written permission. Preserve attribution and copyright notices.
See [source notes](references/source-notes.md).
