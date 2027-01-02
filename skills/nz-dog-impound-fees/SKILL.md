---
name: nz-dog-impound-fees
description: "Look up New Zealand dog pound release, repeat impounding and sustenance fees for Upper Hutt, Whangārei and Tasman. Excludes dog registration, livestock, individual bills and payments."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "northland,wellington,tasman"
  thecolab.category: "government"
  thecolab.source_owner: "Upper Hutt City Council, Whangārei District Council and Tasman District Council"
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
  thecolab.source_url: "https://www.upperhutt.govt.nz/council/fees-and-charges/Animal-management"
  thecolab.allowed_domains: "www.upperhutt.govt.nz,www.wdc.govt.nz,www.tasman.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Dog impound fees

Read one council's published charges for personal, non-commercial use.
Run from the skill folder. All three commands support `--json`.

```bash
python3 scripts/cli.py upper-hutt
python3 scripts/cli.py whangarei --json
python3 scripts/cli.py tasman --json
```

Quoted "Upper Hutt" and Whangārei also work. Give the council, charge label,
NZD amount and conditions together. Use the source's exact repeat wording.
If `meta.partial`, report `skipped_count`, the affected charges in `skipped`
and any `missing` labels. Leave those amounts unknown.

- Upper Hutt specifies a 12 month period. Keep seizure and transport separate.
  Higher actual costs can apply.
- Whangārei gives a rate for third and subsequent impounds. The stock table
  is separate. The dog table does not specify the repeat period.
- Tasman does not give a time unit for sustenance or a repeat period.
  Do not call that amount a daily rate.

Only impounding, sustenance and listed seizure and pound transport are covered.
Other charges may apply. No registration, microchipping, release requirements,
after-hours quotes, payment or calculation of an individual bill.

Cite `meta.publisher`, `source_url`, `latest_data` (effective start or July–June
period in Pacific/Auckland) and UTC `retrieved_at`. Last revision unknown.
`total` counts rows including skips and `returned` counts verified fees. Each result has `charge` and
`fee_nzd`. Include `meta.conditions` with any quote.
See [source notes](references/source-notes.md).

## Reuse

- [Upper Hutt terms](https://www.upperhutt.govt.nz/site-footer/Sub-Footer-Links/Terms-and-conditions/Terms-and-conditions)
  allow personal, informational, non-commercial use of council content only.
  Third-party content is excluded.
- [Whangārei copyright](https://www.wdc.govt.nz/Council/About-the-website/Disclaimer-and-copyright)
  allows personal, informational, non-commercial use. Other copying or
  republication requires prior written permission.
- [Tasman terms](https://www.tasman.govt.nz/my-council/about-us/terms-and-conditions/website-terms-of-use)
  allow personal and non-commercial use unless otherwise stated. Acknowledge
  Tasman District Council and copyright, reproduce accurately and avoid harmful,
  derogatory or misleading use. Third-party rights apply separately.

The council robots.txt files checked for Upper Hutt and Whangārei exclude other paths and set no delay for these fee pages.
