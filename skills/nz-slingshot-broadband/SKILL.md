---
name: nz-slingshot-broadband
description: "Check monthly New Zealand Slingshot home broadband prices, promotions, data limits, modem charges and advertised peak speeds for fibre, 4G wireless or ADSL and VDSL. No address checks, business plans or signup."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "Slingshot"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://www.slingshot.co.nz/fibre-broadband-plans"
  thecolab.allowed_domains: "www.slingshot.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Slingshot home broadband

Choose one New Zealand residential service. Each lookup reads all its
monthly plan cards without an address, login or checkout.

```bash
python3 scripts/cli.py fibre
python3 scripts/cli.py wireless --json
python3 scripts/cli.py dsl
```

`4G` selects wireless. `copper`, `ADSL` and `VDSL` select the shared DSL cards.
Include the published installation estimate and wiring exclusions for copper.
For wireless, distinguish the general billing start from the separate terms
for customers switching from fixed broadband.

Quote NZD per month with the data limit, minimum term, equipment, shipping,
early termination and cap conditions in the results and `meta.terms`.
Keep fibre “from” prices and the discount period together. Discount terms
limit eligibility and include modem rental while the cards quote a rental
charge. Report both and leave the actual charge unknown. Wireless rates
include GST. Fixed cards do not specify GST. Clause 3.7 of the
[general terms](https://www.slingshot.co.nz/terms-and-conditions/general)
adds GST where a charge is not expressed as inclusive.

The speed report month applies only to national busy-time Mbps.
No dated price schedule, guaranteed speed, address availability, weekly
billing, bundle price or eligibility check. Retrieval time is UTC.
Report `meta.skipped` for partial listings.

Read the [broadband](https://www.slingshot.co.nz/terms-and-conditions/broadband),
[promotion](https://www.slingshot.co.nz/terms-and-conditions/promotional-terms)
and [wireless](https://www.slingshot.co.nz/terms-and-conditions/wireless-broadband)
conditions. Slingshot publishes service terms. No open data licence or
commercial reuse permission identified. MIT covers the code.
See [source notes](references/source-notes.md) for parsing and error handling.
