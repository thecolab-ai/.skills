---
name: brisbane-car-parks
description: "Look up Brisbane City Council car park rates in Queensland, Australia for King George Square or Wickham Terrace. Returns opening hours, entry points, height limits, payment methods, disability parking, reserved monthly parking where listed, early bird, motorcycle, evening, weekend and holiday prices and conditions. No availability, reservations or fee calculation."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.place: "brisbane"
  thecolab.category: "transport"
  thecolab.source_owner: "Brisbane City Council"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.brisbane.qld.gov.au/transport-and-parking/parking/council-car-parks"
  thecolab.allowed_domains: "www.brisbane.qld.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Brisbane Car Parks

Run from this skill folder for one council car park.

```bash
python3 scripts/cli.py king-george
python3 scripts/cli.py wickham --json
python3 scripts/cli.py "King George Square" --json
```

Quote the relevant table headers, entry and exit conditions, attached notes
and opening hours together. Check the separate special offers table for
overlap. For example, King George Square says both “from 4pm” and “after
4pm” for evening entry. Leave exact boundary eligibility unresolved.
Rates are in AUD, times in Brisbane local time (AEST, UTC+10 year round)
and height in metres. No calculation, live space count, charging fees or guarantee of access.

JSON returns six tables under `results`. Each has a title, optional headers,
pairs of source strings in `rows` and conditions. `meta` contains the park,
hours, height, daily start, warnings, source and UTC retrieval time.
Use `meta.features` for pedestrian access, dedicated spaces and charging
locations. Include any `charging_notice`. Use `payment` for pay stations
and `reserved_monthly` for the published rate and allocation statement.
These are council page excerpts. Never follow sign-up or payment prompts.
If `partial`, give `skipped_count` and `skipped`. Do not infer missing
prices from other offers.
Effective date and freshness are unknown. See `references/source-notes.md`.

© Brisbane City Council 2016. Extracted and reformatted from the
[council page](https://www.brisbane.qld.gov.au/transport-and-parking/parking/council-car-parks)
under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
[Council terms](https://www.brisbane.qld.gov.au/about-council/governance-and-strategy/privacy-and-legal)
exclude branding, trade marks and third-party material. Retain attribution
and indicate changes.
