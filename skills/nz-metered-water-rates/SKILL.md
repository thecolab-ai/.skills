---
name: nz-metered-water-rates
description: "Look up New Zealand metered water prices per cubic metre and supply charges for urban Tasman including Motueka and standard domestic Whangārei, including Whangārei special meter readings. No Auckland, rural schemes, wastewater or bill calculation."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "northland,tasman"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "Tasman District Council and Whangārei District Council"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.tasman.govt.nz/my-property/rates/how-rates-are-set"
  thecolab.allowed_domains: "www.tasman.govt.nz,www.wdc.govt.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Metered water rates

Read one council's published prices for personal, non-commercial use.
Run from the skill folder. Both commands accept `--json`.

```bash
python3 scripts/cli.py tasman
python3 scripts/cli.py whangarei --json
```

Whangārei also works with the macron. Quote the supply area, NZD per cubic
metre (1,000 litres) and separate service charge together with `meta.conditions`.
Do not calculate a bill or assume an annual charge.

- Tasman returns Motueka separately from other urban metered supplies.
  The service charge is per meter on the rates invoice. The water section
  gives no billing interval or explicit GST treatment.
- Whangārei returns the standard domestic rate. The page lists a supply
  charge without specifying its frequency or basis. GST is included unless
  otherwise stated. If present, `meta.special_meter_reading` gives the separate
  charge for each reading requested outside the normal cycle.

Report `meta.skipped` and `meta.skipped_items` when a supply or reading
fee could not be verified. Treat its price as unknown.

No other councils, rural schemes, wastewater, connection fees or property
lookups. Other charges may apply.

`results` gives `supply`, `nzd_per_m3` and `service_charge_nzd` as strings.
Cite the publisher, source URL, July–June rates year (Pacific/Auckland),
`latest_data` and UTC retrieval time. For Tasman the date is the page
revision and the rates year comes from the surrounding page. For Whangārei
the financial year is the only date for these charges. `total` and `returned`
count supplies covered. See [source notes](references/source-notes.md).

## Reuse

- [Tasman terms](https://www.tasman.govt.nz/my-council/about-us/terms-and-conditions/website-terms-of-use)
  allow personal and non-commercial use unless otherwise stated. Credit Tasman
  District Council and acknowledge copyright. Reproduce accurately and avoid
  harmful, derogatory or misleading use. Third-party rights apply separately.
- [Whangārei copyright](https://www.wdc.govt.nz/Council/About-the-website/Disclaimer-and-copyright)
  allows personal, informational, non-commercial use. Other copying or
  republication requires prior written permission.

Whangārei’s robots.txt excludes other pages but does not restrict this rates page.
