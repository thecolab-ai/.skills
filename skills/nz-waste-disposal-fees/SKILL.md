---
name: nz-waste-disposal-fees
description: "Look up New Zealand tip and waste disposal fees at Whangārei, Horowhenua and Tasman transfer stations, including green waste, rubbish bags, minimums and units. No cost estimates, opening hours or confirmation of acceptance."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "northland,manawatu-whanganui,tasman"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "Whangārei, Horowhenua and Tasman District Councils"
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
  thecolab.source_url: "https://www.wdc.govt.nz/Council/Council-documents/Fees-and-Charges/Rubbish-Disposal-Fees"
  thecolab.allowed_domains: "www.wdc.govt.nz,www.horowhenua.govt.nz,www.tasman.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ waste disposal fees

Read one council's waste schedule from this skill directory.

```bash
python3 scripts/cli.py whangarei
python3 scripts/cli.py horowhenua --json
python3 scripts/cli.py tasman --json
```

Keep each item with its site, fee, unit, applicable headings, minimums and notes.
Report prices as printed in NZD, GST inclusive unless stated. Keep "POA",
"Not accepted" and cross-references as written. A listed rate cannot confirm
acceptance, opening times or an individual bill. Never calculate a load cost.

- **Whangārei** covers kerbside and council transfer stations. The Re:Sort Centre
  is excluded. Preserve Uretiti operating conditions and the printed "ton" unit.
- **Horowhenua** distinguishes privately operated Levin from Foxton and Shannon.
  Retain Levin's mixed-load rule, EFTPOS requirements and separate Green Waste and
  General Waste prices. Foxton and Shannon can use different units in the same row.
  Avoid extending a site-specific rate to other stations.
- **Tasman** covers waste management up to the separate regional landfill section.
  York Valley and Eves Valley landfill charges are excluded. Check restrictions on
  mixed loads, weighbridge availability and material acceptance.

JSON returns all included sections in page order. Read `conditions` and the
ordered `rows` together. A row is a heading or `note`, an `item` with `fee`,
or an item with both `green_waste` and `general_waste`. `meta.total` counts
sections and `fee_rows` counts item rows including non-monetary entries.
Cite the council, source URL, July–June fee year (`latest_data`, Pacific/Auckland)
and UTC retrieval time. Prices can change within a year. Revision date unknown.
Missing, out-of-year or changed tables produce errors. See [source notes](references/source-notes.md).

## Reuse

- [Whangārei copyright](https://www.wdc.govt.nz/Council/About-the-website/Disclaimer-and-copyright) permits personal, informational, non-commercial use. Other copying or republication requires permission.
- [Horowhenua copyright](https://www.horowhenua.govt.nz/General-Pages/Disclaimer-and-Copyright) allows printing individual pages and downloading a single copy for personal, non-commercial use. Reproduce accurately, avoid misleading or derogatory use and acknowledge the source and council copyright.
- [Tasman terms](https://www.tasman.govt.nz/my-council/about-us/terms-and-conditions/website-terms-of-use) allow personal, non-commercial use with source and copyright acknowledged. Reproduce accurately and avoid derogatory or misleading use. Obtain written permission for other uses.
