---
name: auckland-transfer-fees
description: "Check Auckland Enviro NZ transfer station fees at Patiki Road, Constellation Drive, Wiri or Pukekohe. Look up refuse and green waste weight bands, other fees, minimum charges, exclusions and payment notes. No cost estimates, bookings or opening hours."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "auckland"
  thecolab.place: "auckland"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "Enviro NZ Services Ltd"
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
  thecolab.source_url: "https://environz.co.nz/facilities"
  thecolab.allowed_domains: "environz.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Auckland Transfer Fees

Use `scripts/cli.py` only for bounded public read-only pages. Do not add account,
cart, checkout, booking, or payment flows. Read `references/source-notes.md` and
verify parsers with fixtures before running `scripts/smoke_test.py`.

Return data with the provenance envelope from `scripts/provenance.py`: source
URL, publisher, retrieval time, known data licence and source-stated latest data.
See `references/source-notes.md` for errors and optional spatial output.
Look up the published schedule for one of four [Enviro NZ facilities](https://environz.co.nz/facilities)
in Auckland. The station argument is required. Omit the optional search text
to read all charges, or match part of an item heading without regard to case.
Station names also accept "Pātiki Road" and "Constellation Drive". Both
"green waste" and "greenwaste" select Green. Matching ignores accents,
quotes and dash variants. The station address is included when available.

```bash
python3 scripts/cli.py patiki refuse --json
python3 scripts/cli.py wiri green
python3 scripts/cli.py pukekohe whiteware --json
python3 scripts/cli.py constellation polystyrene
```

- Quote the station, price and the complete printed band or unit together.
  Prices are GST-inclusive NZD. Some rows are per tonne, others cover a
  kilogram band, item or weigh. Keep any minimum charge or quantity limit.
  A blank minimum note is unknown. A stated "no minimum" is explicit.
- Include the relevant exclusions and notes, especially green waste conditions
  and payment restrictions, even for filtered results. Do not calculate a
  charge, assign a material to a band or guarantee it will be accepted.
- Cite the facility URL, schedule effective date (`latest_data`, Pacific/Auckland)
  and UTC retrieval time. The page has no separate fee revision timestamp.
  Mention stale warnings. The lookup excludes opening hours, kerbside services,
  bin hire and bookings.
- `listed` counts all charges and `total` the matches on the unpaged schedule.
  If `partial` is true, report `skipped_count` and the affected labels in
  `skipped`. Unreadable fees are unknown. Bad inputs and verified heading
  misses return 2, access refusals 4, network failures 5 and unverified
  schedules or misses with skipped rows 6.

© Enviro NZ Services Ltd. [Terms and Conditions](https://environz.co.nz/about/terms-and-conditions)
link to terms for bin hire, wheelie bins, direct debit and social media. No
open licence for the facility schedules was identified. Attribute Enviro NZ
and check permission before reuse. See [source notes](references/source-notes.md).
