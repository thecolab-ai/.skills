---
name: nt-registration-fees
description: "Australian Northern Territory vehicle registration fee tables by engine size, term, trailer tare and electric vehicle type. Includes inspection, transfer, plate and temporary licence charges. No personal quote or heavy vehicle registration schedule."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nt"
  thecolab.category: "transport"
  thecolab.source_owner: "Northern Territory Government of Australia"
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
  thecolab.source_url: "https://nt.gov.au/driving/rego/fees/registration-fees"
  thecolab.allowed_domains: "nt.gov.au"
  thecolab.last_verified: "2026-12-26"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NT Motor Vehicle Registry registration fees

Read a table group from the [NT Government schedule](https://nt.gov.au/driving/rego/fees/registration-fees).

```bash
python3 scripts/cli.py light
python3 scripts/cli.py electric --json
python3 scripts/cli.py other --json
```

- **light** shows both engine size tables in cc. Retain the source group
  captions. The ranges overlap and the first table includes 3000cc
  despite its caption saying less than 3000cc. Do not select a band.
- **motorcycle** uses cc. **trailer** covers trailers and caravans by
  tare in kg. **electric** has distinct private-use plug-in rows and
  one hybrid rule across all terms. **club** includes rally cars.
- **inspection** gives prescribed fees. **other** includes administration,
  plates, history searches, certificates, transfers and temporary licences.
  Preserve percentages and conditions. The temporary licence table
  leaves exactly 4.5 tonnes unspecified.
- Give section, item, basis, term, AUD charges, warning and source.
  Include page modification date (`latest_data`, zone unspecified)
  and UTC retrieval time. Effective dates are unknown. No personal
  quote, eligibility decision, calculator or heavy registration lookup.
  Quote `meta.condition` when present. The plug-in concession start date
  applies to concessions only. The optional `breakdown_url` links to the
  government's fee breakdown PDF for light vehicles, motorcycles or trailers.
- JSON counts all rows of the selected group. When `partial` is true,
  report `skipped_count` and identify the affected items from `skipped`.
  See [source notes](references/source-notes.md).

© Northern Territory Government of Australia.
[Copyright and disclaimer](https://nt.gov.au/page/copyright-disclaimer-and-privacy)
restrict reproduction and reuse to permitted fair dealing for private
study, research, criticism or review, or express Creative Commons terms.
No specific CC grant found. Do not assume commercial reuse is allowed.
