---
name: whangarei-water
description: "Read New Zealand Whangārei District Council’s dated Whau Valley and Wilsons dam levels, water restriction notice, and level 1 to 4 tables by residential or commercial activity. No water safety advice or individual permission checks."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "northland"
  thecolab.place: "whangarei"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "Whangarei District Council"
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
  thecolab.source_url: "https://www.wdc.govt.nz/Services/Water-services/Water-Supply"
  thecolab.allowed_domains: "www.wdc.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Whangarei Water

Read Whangarei District Council's two published dam percentages or look up the district water restriction notice and guideline tables.

```bash
python3 scripts/cli.py dams --json
python3 scripts/cli.py restrictions --sector residential "Garden watering" --json
python3 scripts/cli.py restrictions --sector commercial pools
```

- [Dam levels](https://www.wdc.govt.nz/Services/Water-services/Water-Supply/Water-supply-network) include the council's update date. Report that date with both percentages. The CLI flags readings older than a week as potentially stale. Never infer restrictions from storage.
- [Water restrictions](https://www.wdc.govt.nz/Services/Water-services/Water-Supply/Water-restrictions) returns the council's undated notice and level definitions in metadata. Current applicability is unknown. Keep the notice and date warning alongside results and check the council page for changes. The dam update date does not apply here.
- Omit both filters to see all guideline rows. The optional fragment matches an activity heading or water use. `--sector` takes `residential` or `commercial`. Each row includes the council's Yes or No under each of its four headings. These are source entries only. This skill does not decide which level applies or whether someone may use water.
- Dates are local to Pacific/Auckland. Retrieval timestamps are UTC. JSON includes matched and listed row counts. Invalid or unmatched filters exit 2, access refusals 4, network failures 5 and inconsistent source data 6.

© Whangarei District Council. The [copyright statement](https://www.wdc.govt.nz/Council/About-the-website/Disclaimer-and-copyright) limits reproduction, storage and use to personal, informational and non-commercial purposes. Other copying or republication requires prior written permission. See [source notes](references/source-notes.md).
