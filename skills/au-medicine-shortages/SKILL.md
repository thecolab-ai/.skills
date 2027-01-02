---
name: au-medicine-shortages
description: "Look up Australia's TGA medicine shortage reports by active ingredient, trade name or ARTG number. Find reported availability, expected supply impact dates, severity and discontinuations. No pharmacy stock or treatment advice."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "health"
  thecolab.source_owner: "Therapeutic Goods Administration"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://apps.tga.gov.au/PROD/MSI/Search/Index?shortagetype=All"
  thecolab.allowed_domains: "apps.tga.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian medicine shortages

For permitted research use, query the [TGA Medicine Shortage Reports Database](https://apps.tga.gov.au/PROD/MSI/Search/Index?shortagetype=All)
with Python 3.10+. The CLI checks the active export against the public report list.

```bash
python3 scripts/cli.py 15394
python3 scripts/cli.py dinoprostone --status current --json
```

- A number matches the exact ARTG ID (AUST R). Otherwise quote a product
  or ingredient substring. Matching ignores case and happens locally.
  Keep the strength, form, ARTG ID and last update with each match.
- By default all report statuses are included. Filter with `--status`
  Current, Anticipated, Resolved or Discontinued. Report the source's status
  even if a date has passed. A market deletion can be scheduled in the future.
- `impact_start` and `impact_end` are reported supply impact dates.
  They do not guarantee resupply. Missing dates are null. These national
  reports cannot confirm pharmacy stock or establish availability by absence.
  No archived reports, substitutions, dosing or treatment advice.
- `latest_data` is the export generation time with no zone stated. Retrieval
  is UTC. See [source notes](references/source-notes.md) for cross-checks and
  date limits. The TGA does not guarantee completeness, currency or accuracy.

## Reuse

© Commonwealth of Australia. The [TGA copyright notice](https://www.tga.gov.au/about-us/using-our-website/copyright)
permits fair dealing including private study and research and reproduction
allowed under the Copyright Act 1968. Permitted reproductions must credit the
Commonwealth and include the original copyright and [disclaimer](https://www.tga.gov.au/about-us/using-our-website/disclaimer)
notices. Retransmission, distribution and commercialisation require prior
written approval. Do not use the site to sell products or services or drive
commercial traffic. Link to the original when reuse is unauthorised.

Use `scripts/test_contract.py` offline and `scripts/smoke_test.py` for one live lookup.
