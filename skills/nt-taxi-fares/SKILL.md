---
name: nt-taxi-fares
description: "Look up Northern Territory, Australia maximum taxi fares and published prepaid estimates for Darwin, Palmerston, Alice Springs, Katherine, Tennant Creek and Nhulunbuy (Gove). Includes waiting, high occupancy and special journey rates. No fare calculation or booking."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "nt"
  thecolab.category: "transport"
  thecolab.source_owner: "Northern Territory Government"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://nt.gov.au/driving/industry/commercial-passenger-vehicles/taxi-areas-meters-and-fares"
  thecolab.allowed_domains: "nt.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Northern Territory taxi fares

From this directory, use Python 3.10+ and internet access to read the
[NT Government tables](https://nt.gov.au/driving/industry/commercial-passenger-vehicles/taxi-areas-meters-and-fares).

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --area Tennant --section rates --json
python3 scripts/cli.py --area Gove --section prepaid --json
```

- JSON is the default. The unfiltered view covers all five declared areas on one page. Use a unique case-insensitive area substring and optionally select `rates` or `prepaid`.
- Report AUD, Darwin local time (ACST, UTC+09:30 year-round), the area, period or distance, and the complete row. Rates are maximum fares within declared areas. Preserve per-trip units in Tennant Creek even where the column heading mentions kilometres. Include special journey text where present. Null passenger columns are unpublished.
- Prepaid estimates are the published distance bands only. Do not interpolate or quote them as final fares. Carry through `meta.conditions`, including occupancy restrictions, prepayment window, airport toll, cleaning, card surcharge and subsidy exemption. No minibus prices, boundary checks, trip costing or booking.
- Quote the source URL and UTC retrieval time. `rates_as_of` is the government's rate date. The prepaid schedules have no separate date. `latest_data` is the page modification date. A local 550-day limit on the rate date guards against old pages.
- Check `partial`, `issues` and the counts before quoting. Missing or repeated expected rows count once per unavailable area and period or distance. Exit 2 means invalid input, 4 blocked, 5 network failure and 6 unverifiable data. This site sometimes returns HTTP 403, including on cloud networks. Try a home connection or check the linked page.

[NT Government copyright](https://nt.gov.au/page/copyright-disclaimer-and-privacy) restricts reproduction and reuse to specified fair dealing purposes or an express Creative Commons licence. No open licence was identified for this page. Check permission for reuse, including commercial use. See [source notes](references/source-notes.md).
