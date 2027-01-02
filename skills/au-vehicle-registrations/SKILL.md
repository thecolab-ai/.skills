---
name: au-vehicle-registrations
description: "Look up Australian motor vehicles on register at 31 January, nationwide or by state or territory, in BITRE annual estimates. Gives separate vehicle class and motive power counts, including electric and hybrid categories. No registration checks, new sales or individual records."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "transport"
  thecolab.source_owner: "Bureau of Infrastructure and Transport Research Economics"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.bitre.gov.au/roads-vehicles"
  thecolab.allowed_domains: "www.bitre.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian registered motor vehicles

From this folder, read the newest *Road vehicles Australia* workbook linked
by [BITRE](https://www.bitre.gov.au/roads-vehicles). Select the national
estimate with `au` or use `nsw`, `vic`, `qld`, `sa`, `wa`, `tas`, `nt` or `act`.

```bash
python3 scripts/cli.py au
python3 scripts/cli.py ACT --year 2025 --json
```

Omit the year for the latest snapshot. The workbook includes two earlier
years. Report the 31 January date, state or territory of registration,
vehicle counts, publication date, workbook link and UTC retrieval time.
Source dates are Australian calendar dates. These are aggregate estimates
for unrestricted public road use, excluding caravans, trailers and plant.

- Table 1 groups motor vehicles by vehicle type.
- Table 5 groups the same population by motive power. Keep BEV and FCEV
  combined, HEV separate from PHEV and the two Other labels distinct.
  Quote the source definitions.

Do not infer cross-tabulations or add the two tables. Small counts can be
perturbed for confidentiality. Use the published totals. Preserve published
zeroes and report any skipped estimates as unknown.

Credit BITRE, *Road vehicles Australia*, using the returned copyright line.
For the [2026 publication](https://www.bitre.gov.au/resource/roads-vehicles/road-vehicles-australia-january-2026),
© Commonwealth of Australia 2026. The [report, PDF page 4](https://www.bitre.gov.au/sites/default/files/documents/bitre-road-vehicles-australia-january-2026.pdf)
licenses the publication under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
except for the Coat of Arms, photos and graphics. The fixture trims cells.
Results select and rearrange published rows and normalise whitespace.
See [source notes](references/source-notes.md).
