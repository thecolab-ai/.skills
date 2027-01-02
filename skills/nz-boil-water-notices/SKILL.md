---
name: nz-boil-water-notices
description: "Read New Zealand boil water notices, affected supplies, dates and explicit no-notice statements for Kaikōura and Hurunui, Mackenzie, Ashburton or Tararua. No nationwide coverage, address matching or water safety determination."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "canterbury,manawatu-whanganui"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "Kaikōura Hurunui Water Services and district councils"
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
  thecolab.source_url: "https://khws.co.nz/boil-water-notices/"
  thecolab.allowed_domains: "khws.co.nz,www.mackenzie.govt.nz,www.ashburtondc.govt.nz,www.tararuadc.govt.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Published boil water notices

Read the selected supplier's boil water section. Give its name, source URL and UTC retrieval time with every answer. Report the source's wording and dates. **Current status and safety are unknown.** These pages may lag other alerts. A missing area, an old date or a no-notice statement cannot establish safe drinking water or whether an address is served.

```bash
python3 scripts/cli.py kaikoura-hurunui
python3 scripts/cli.py mackenzie --json
python3 scripts/cli.py ashburton --json
python3 scripts/cli.py tararua --json
```

Full council names work as quoted arguments. `Kaikōura` and `Hurunui` both return the shared supplier page covering both districts.

- [Kaikōura Hurunui Water Services](https://khws.co.nz/boil-water-notices/) publishes a table of supplies, notice types, dates and times. Dates are converted from day/month/year. Times are as printed in the NZ context (Pacific/Auckland). The page edit date is unknown.
- [Mackenzie](https://www.mackenzie.govt.nz/services/water/water-alerts) separates ongoing and temporary notices. Include both headings and distinguish advisory dates in the text from page edits. Links are returned without fetching.
- [Ashburton](https://www.ashburtondc.govt.nz/services/water-services/projects-and-information/maintenance-shutdowns%2C-restrictions-and-notices) lists affected supplies above water restrictions. Its robots.txt disallows automated access to this path for named crawlers including GPTBot. Check that your use is allowed.
- [Tararua](https://www.tararuadc.govt.nz/services/water-and-wastewater/boil-water-notices) separates current notices from previous ones. Only the current section is returned.

Mackenzie records include the supply and, when labelled, `advisory_date` and `updated` at month precision. Ashburton includes `affected_area` and `notice_type` for a single clearly labelled supply. Keep the original text for context.

`meta.total` counts table rows or text blocks including skips. `returned` counts verified records. Report any `skipped_count` and `skipped` names. These counts do not measure active notices. Only explicit absence statements in `meta.statements` can establish an empty section. Empty lists exit 0 with a warning. `paging_complete` covers the one selected page. Where present, `latest_data` is a page edit. No history, restriction levels or other types of water warnings. See [source notes](references/source-notes.md).

Some council sites, including Ashburton, can refuse cloud servers. Run from a home connection if blocked.

## Reuse

[Mackenzie](https://www.mackenzie.govt.nz/pages/terms-of-use), [Ashburton](https://www.ashburtondc.govt.nz/about-this-site/website-terms-and-conditions) and [Tararua](https://www.tararuadc.govt.nz/site-details/copyright) permit personal, non-commercial use of council material subject to their terms. Credit each source and council copyright, reproduce accurately and avoid harmful, misleading or derogatory use. Other rights including third-party content are reserved. Mackenzie and Ashburton require written permission for commercial use. See also [Tararua terms](https://www.tararuadc.govt.nz/site-details/terms-and-conditions). No open licence or commercial grant was found on the Kaikōura Hurunui Water Services page.
