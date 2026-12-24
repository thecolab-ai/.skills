---
name: nz-wood-burners
description: "Search New Zealand’s Ministry for the Environment list of authorised wood and pellet burners by model, manufacturer or council authorisation number. Returns emissions, efficiency, fuel, water heater and testing caveats. No local installation or compliance decision."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "government"
  thecolab.source_owner: "Ministry for the Environment"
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
  thecolab.source_url: "https://environment.govt.nz/guides/authorised-wood-burners/"
  thecolab.allowed_domains: "environment.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Authorised wood and pellet burners

Search the [Ministry for the Environment list](https://environment.govt.nz/guides/authorised-wood-burners/) for an appliance or manufacturer. The site can refuse cloud servers. Run it from a home connection if blocked.

```bash
python3 scripts/cli.py --find "Masport F3300C"
python3 scripts/cli.py --number 03001 --json
python3 scripts/cli.py --number N0020
```

Omit both filters to read the full list. `--find` takes a substring, ignoring case and macrons. `--number` matches a complete ECan or Nelson number, ignoring case and preserving leading zeroes. Both filters together narrow the results. A miss or blank council number leaves authorisation unknown.

- Return each variant separately, including type, fuel and water heater. Names and authorisation numbers can repeat.
- Quote test emissions in grams of particles per kilogram of dry wood (g/kg) and thermal efficiency in percent. Include the appliance `note`, report links, any `discrepancy` and the page's testing footnote. Do not assign the footnote to an unmarked appliance.
- Cite the Ministry, URL, publication date (`latest_data`, NZ calendar) and UTC retrieval time. Individual testing dates are unknown. `total` and `matched` count rows before and after the local filters. The whole table is on one page.
- Regional rules can be stricter. The list records national testing information at publication. Do not decide whether a burner can be installed or used at an address.

The [Ministry copyright statement](https://environment.govt.nz/about-this-site/copyright/) applies [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) unless otherwise indicated. Attribute the Ministry for the Environment and indicate filtering and reformatting. See [source notes](references/source-notes.md).
