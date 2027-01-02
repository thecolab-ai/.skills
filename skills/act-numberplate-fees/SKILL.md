---
name: act-numberplate-fees
description: "Read Australian Capital Territory number plate fees for exchange, replacement, remakes, storage, transfers of rights, out-of-sequence plates, bike racks and slogans. Includes material and ownership conditions. No ordering, availability or total cost estimates."
license: MIT
compatibility: "Requires Python 3.10+, IANA time zone data for Australia/Sydney and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "act"
  thecolab.category: "transport"
  thecolab.source_owner: "Access Canberra © Australian Capital Territory"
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
  thecolab.source_url: "https://www.accesscanberra.act.gov.au/driving-transport-and-parking/vehicle-and-transport-related-fees/numberplate-fees"
  thecolab.allowed_domains: "www.accesscanberra.act.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ACT numberplate charges

Run once from the skill folder for the [Access Canberra numberplate fee tables](https://www.accesscanberra.act.gov.au/driving-transport-and-parking/vehicle-and-transport-related-fees/numberplate-fees).

```bash
python3 scripts/cli.py all --json
```

Omit `--json` for text. For one table replace `all` with `exchange`, `replacement`, `remake`, `sequence` (out of sequence), `storage`, `transfer` (transfer of rights), `rack` (bike rack) or `slogan` (custom slogans and logos).

Quote the heading and full item, including existing registration or ownership requirements, material, size, number of plates, series, digit ranges and minimum storage period. Keep Nil and Nil fee as published. Give AUD, the as-at date in Canberra, retrieval time in UTC, source link and any skipped rows.

**Remake, transfer and initial purchase are different transactions.** The European remake rows apply to existing owners. This schedule excludes initial purchase prices on the [non-standard plates page](https://www.accesscanberra.act.gov.au/driving-transport-and-parking/numberplates/non-standard-numberplates). No availability, order submission, eligibility decision or total calculations.

Allow at least 20 seconds between requests per [robots.txt](https://www.accesscanberra.act.gov.au/robots.txt). Access can intermittently return 403. No charge is verified on failure.

Credit Access Canberra, © Australian Capital Territory, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). [Copyright and disclaimer](https://www.accesscanberra.act.gov.au/copyright-and-disclaimer) excludes third-party material, some branding and separately licensed content. Tables selected and formatting simplified. See [source notes](references/source-notes.md).
