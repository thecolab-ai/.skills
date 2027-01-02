---
name: nz-border-levies
description: "Read New Zealand Customs border processing levies for air, private boat and cruise travellers. Includes published arrival and departure rates, MPI and Customs components, periods, GST treatment and ticket collection. No personal charges, exemptions or visa fees."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "travel-and-tourism"
  thecolab.source_owner: "New Zealand Customs Service"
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
  thecolab.source_url: "https://www.customs.govt.nz/travel-to-and-from-new-zealand/border-processing-levies"
  thecolab.allowed_domains: "www.customs.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ traveller border processing levies

Read [NZ Customs’ border processing levy schedules](https://www.customs.govt.nz/travel-to-and-from-new-zealand/border-processing-levies) from this skill directory.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py
```

Return both published periods and the direction and travel mode with every row.
Quote the Customs component, MPI biosecurity component and published total in
NZD excluding GST. Preserve “Nil”. Include the source's ticket and private
arrival collection wording. These are published figures only. No GST
calculation, combined trip costs, individual liability, exemptions or visa fees.

Include page update (Pacific/Auckland assumed), UTC retrieval and warnings.
The page timestamp can predate the schedules. Never extend a date range or
infer that a listed figure still applies. Report partial results and skipped
rows as unknown. An unverified date boundary or GST statement is an error.

[Customs terms of use](https://www.customs.govt.nz/about-us/about-this-website/terms-of-use)
disclaim accuracy and liability. No endorsement implied. [Copyright](https://www.customs.govt.nz/about-us/about-this-website/copyright)
requires written attribution. This work is based on New Zealand Customs data
licensed by New Zealand Customs Service for re-use under
[Creative Commons Attribution 4.0 International](https://creativecommons.org/licenses/by/4.0/).
Text is selected, regrouped and summarised. Third-party material and government
emblems are excluded.

See [source notes](references/source-notes.md) and `scripts/provenance.py`.
Use `scripts/test_contract.py` offline and `scripts/smoke_test.py` for a live check.
