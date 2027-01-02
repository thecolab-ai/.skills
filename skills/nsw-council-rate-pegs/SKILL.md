---
name: nsw-council-rate-pegs
description: "Look up NSW council rate pegs in Australia for 2026-27 and 2027-28. Find IPART's final and core rate peg and population factor for each NSW local council. Excludes special variations, individual rates bills and service charges."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "government"
  thecolab.source_owner: "Independent Pricing and Regulatory Tribunal"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.ipart.nsw.gov.au/Home/Industries/Local-Government/For-Ratepayers/The-rate-peg"
  thecolab.allowed_domains: "www.ipart.nsw.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW council rate pegs

Use the final results published by the [Independent Pricing and Regulatory
Tribunal (IPART)](https://www.ipart.nsw.gov.au/Home). Run in this directory.

```bash
python3 scripts/cli.py --year 2027-28 --council Sydney
python3 scripts/cli.py --year 2026-27 --council Blacktown --json
```

- Always select a financial year, July to June in Australia/Sydney.
  Only the 2026-27 and 2027-28 decisions are covered. No automatic
  selection of a current or future year.
- Supply part of a name, ignoring case. Preserve separate results such
  as Sydney and North Sydney. Omit the council to get the whole table.
- Report the final rate peg, core rate peg and population factor as
  percentages. Include the financial year, source URL, attribution and
  UTC retrieval time. The table gives no individual row update dates.
- The rate peg limits the increase in council general income overall.
  Changes to individual bills may differ. The tables exclude special
  variations and catch-up amounts. The peg does not cover stormwater,
  waste collection, water or wastewater charges. Do not calculate bills.

Retain the returned IPART credit and link to its home page.
[IPART copyright](https://www.ipart.nsw.gov.au/Home/About-IPART/Footer-Links/Copyright)
specifies CC BY 3.0 Australia with exceptions including third-party
material, brands, tools and models. Selected columns from final results
tables are reformatted as percentages. No model is used.
See `references/source-notes.md`.

The site’s robots.txt excludes /search/ and permits the public pages read here.
