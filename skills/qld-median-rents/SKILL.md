---
name: qld-median-rents
description: "Look up median weekly rents for new tenancies and new rental bonds lodged by postcode in Queensland, Australia. Returns the latest RTA quarter for flats, houses and townhouses by bedroom count. Excludes asking rents, individual properties and existing lease prices."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.category: "housing-and-property"
  thecolab.source_owner: "Residential Tenancies Authority, Queensland"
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
  thecolab.source_url: "https://www.rta.qld.gov.au/forms-resources/rta-data-releases/median-rents-quarterly-data"
  thecolab.allowed_domains: "www.rta.qld.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Queensland median weekly rents

Run from the skill folder. Each lookup downloads the quarterly workbook once
(about 6 MB) and filters locally by four-digit postcode.

```bash
python3 scripts/cli.py 4000 --json
python3 scripts/cli.py 4870
```

Quote the postcode, dwelling, bedroom count, reporting quarter and source.
For example, `Flat 2` means a two-bedroom flat or unit. The eight rows are
the dwelling categories on the rent sheet. The separate bonds sheet also
lists “Other” and “All dwellings”, so these eight counts cannot give a
postcode total.

- `median_aud_per_week` covers new tenancies commencing that quarter.
- `new_bonds_lodged` counts lodgements during that quarter. The two measures
  have different definitions. Do not treat the count as a sample size.
- Null or “unknown” means the source cell was blank. Never fill gaps from
  another quarter or report a blank as zero. `complete` covers retrieval
  of all eight rows. Missing figures are counted separately.
- `meta.latest_data` is the published quarter. `updated` is the workbook's
  last update date. Use Queensland dates (AEST, UTC+10 year-round).
  Retrieval time is UTC.

The [RTA release](https://www.rta.qld.gov.au/forms-resources/rta-data-releases/median-rents-quarterly-data)
recommends year-on-year comparisons. This skill reads only the latest quarter.
See [source notes](references/source-notes.md) for validation and limitations.

The workbook's Contents sheet specifies [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
© The State of Queensland (Residential Tenancies Authority). The data is
filtered and reformatted. The [website copyright notice](https://www.rta.qld.gov.au/copyright)
uses CC BY 3.0 Australia with exceptions for third-party content, trademarks and
the logo. The [disclaimer](https://www.rta.qld.gov.au/disclaimer) limits warranties
about accuracy and completeness.
