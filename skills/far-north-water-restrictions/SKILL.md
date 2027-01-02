---
name: far-north-water-restrictions
description: "Look up water restriction levels and council rule text for Far North towns in Northland, New Zealand, including Kerikeri, Kaitāia, Paihia and Hokianga supplies. Excludes private supplies, exemptions and boil water notices."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "northland"
  thecolab.place: "far-north"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "Far North District Council"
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
  thecolab.source_url: "https://www.fndc.govt.nz/Services/Water/water-supply-restriction-levels"
  thecolab.allowed_domains: "www.fndc.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "degraded"
  thecolab.maintainer: "@adam91holt"
---

# Far North water restrictions

Run in the skill folder. Each lookup reads all eight council supply notices
from [Far North District Council](https://www.fndc.govt.nz/Services/Water/water-supply-restriction-levels).

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --town Rawene --json
python3 scripts/cli.py --town Kerikeri
```

- Omit `--town` to see the eight combined supply names. A town or full supply
  name must match exactly, ignoring case and accents. Keep the published
  supply name, level and rule together. Each result describes a council
  supply. A town name alone cannot establish that a property uses it.
- Carry through `meta.warnings` and the page update time. The general
  overview can conflict with individual listings. In that case quote both
  and say the page is inconsistent. Never infer that restrictions have
  ended from the overview or an empty result.
- `meta.latest_data` is the page modification timestamp in New Zealand local
  time, with its published offset. It does not establish when a restriction
  starts or ends. Retrieval is UTC. Pages older than 30 days are flagged.
- Some requests receive HTTP 403 even within New Zealand. Exit 4 means
  blocked or rate limited. No level is available from a failed lookup.

Copyright Far North District Council. The [website terms](https://www.fndc.govt.nz/Council/Performance-and-transparency/terms-and-conditions)
describe good-faith publication and prohibit misuse. No general reuse licence
was identified. The fixture uses substitute wording.

See [source notes](references/source-notes.md) for parsing and date checks.
Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for fixture
checks and one live request.
