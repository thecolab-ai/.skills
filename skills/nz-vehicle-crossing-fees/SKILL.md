---
name: nz-vehicle-crossing-fees
description: "Read New Zealand driveway vehicle crossing application, permit or inspection fees for Waitaki, Mackenzie, Manawatū, Kāpiti Coast or Palmerston North. Includes Waitaki bond terms. No construction quotes or approval decisions."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "canterbury,otago,manawatu-whanganui,wellington"
  thecolab.category: "transport"
  thecolab.source_owner: "Waitaki, Mackenzie, Manawatū and Kāpiti Coast district councils and Palmerston North City Council"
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
  thecolab.source_url: "https://www.waitaki.govt.nz/Services/Fees-and-Charges/Roads-and-Footpaths"
  thecolab.allowed_domains: "www.waitaki.govt.nz,www.mackenzie.govt.nz,www.mdc.govt.nz,www.kapiticoast.govt.nz,www.pncc.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Vehicle crossing fees

Read a council's listed charges for the driveway crossing between the road
and property boundary. Run from this directory. All options accept `--json`.

```bash
python3 scripts/cli.py waitaki
python3 scripts/cli.py mackenzie --json
python3 scripts/cli.py manawatu --json
python3 scripts/cli.py kapiti --json
python3 scripts/cli.py palmerston-north
```

Full names such as `"Kāpiti Coast District Council"` work with or without
macrons. Kāpiti, Mackenzie and Manawatū can refuse cloud connections.

- Waitaki lists a GST-inclusive application fee and a separate conditional
  bond. Preserve the full refund and administration wording.
- Mackenzie lists an application fee. Its page timestamp can be much
  older than the embedded fee year.
- Manawatū lists consent with a Corridor Access request.
- Kāpiti covers a new crossing or an upgrade.
- Palmerston North quotes GST-inclusive **per inspection** fees. Keep the
  T1, T2 and T3 categories distinct.

Keep `charge`, `basis` and `fee_nzd` together. Cite the council, copyright,
URL, July–June fee year (`latest_data`, Pacific/Auckland), `page_updated`
when known, and UTC retrieval time. Report conditions including GST
uncertainty, `returned` out of `total` and any skipped charges.
One unpaged schedule per council. Other charges may apply. No construction
costs, general road works fees, totals or eligibility checks.
See [source notes](references/source-notes.md).

## Reuse

- [Waitaki](https://www.waitaki.govt.nz/About-this-site) permits personal,
  informational, non-commercial use with source and copyright acknowledged.
- [Mackenzie](https://www.mackenzie.govt.nz/pages/terms-of-use) and
  [Manawatū](https://www.mdc.govt.nz/site-details/copyright-notice)
  allow personal non-commercial use with source and copyright acknowledged.
  Reproduce accurately. Avoid derogatory or misleading use. Third-party
  rights apply. See [Manawatū terms](https://www.mdc.govt.nz/site-details/terms-and-conditions).
- [Kāpiti](https://www.kapiticoast.govt.nz/legal-notices/copyright-and-conditions-of-use/)
  reserves copyright. Use as permitted by the Copyright Act 1994. Substantial
  republication requires prior written permission.
- [Palmerston North](https://www.pncc.govt.nz/SiteInfo/TermsConditions)
  publishes council content under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
  Retain `meta.licence` and identify changes. Fields are selected and
  whitespace normalised. Third-party content and branding have separate terms.

The council robots.txt exclusions for Waitaki, Mackenzie and Manawatū do not cover the fee pages used here.
