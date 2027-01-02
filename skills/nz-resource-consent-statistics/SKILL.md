---
name: nz-resource-consent-statistics
description: "Look up New Zealand resource consent processing by council in the Ministry for the Environment National Monitoring System annual dataset. Count published records by decision, notification, consent type, application type and statutory timeframe flag. No current applications, individual properties or legal advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "Ministry for the Environment"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://environment.govt.nz/what-government-is-doing/areas-of-work/rma/national-monitoring-system/"
  thecolab.allowed_domains: "environment.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "gated"
  thecolab.maintainer: "@adam91holt"
---

# NZ resource consent statistics

Use the Ministry for the Environment's [National Monitoring System](https://environment.govt.nz/what-government-is-doing/areas-of-work/rma/national-monitoring-system/) to count published section 1.5 records. The website blocks some cloud servers. Run from a home connection in New Zealand if blocked.

```bash
python3 skills/nz-resource-consent-statistics/scripts/cli.py --council Auckland --council "Christchurch City" --json
```

Omit `--council` for all reporting councils. Use exact names or unique fragments. Case and macrons are optional. Request several councils in one invocation to avoid repeating the workbook download (about 24 MB).

- Give the NZ reporting period and workbook update date separately. The verified release covers 1 July 2024 through 30 June 2025 and was updated 28 April 2026. Retrieval time is UTC.
- State the number of records. A bundle can have several records. Applications, reviews and incomplete records are included. These counts cannot establish how many distinct projects applied or how long a new application will take.
- Each breakdown covers the same records. Keep unknowns separate from negative answers. A statutory timeframe flag is the council's recorded answer. No deadlines or compliance conclusions are calculated.
- The [Ministry copyright statement](https://environment.govt.nz/about-this-site/copyright/) licenses material under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) unless otherwise indicated. Attribute the Ministry for the Environment and identify these as grouped counts. The fixture trims a published row to categorical fields.

See [source notes](references/source-notes.md) for boundaries. Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for a live query.
