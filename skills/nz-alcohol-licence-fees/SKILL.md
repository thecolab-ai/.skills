---
name: nz-alcohol-licence-fees
description: "Read New Zealand alcohol licence fees in Horowhenua, Palmerston North and Whangārei. Includes applications, annual fees by risk category, special events and manager certificates. No risk scoring or eligibility decisions."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "northland,manawatu-whanganui"
  thecolab.category: "government"
  thecolab.source_owner: "Horowhenua and Whangārei district councils and Palmerston North City Council"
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
  thecolab.source_url: "https://www.horowhenua.govt.nz/Services/Business-Services/Alcohol-Licensing/Alcohol-Licensing-Fees-Charges"
  thecolab.allowed_domains: "www.horowhenua.govt.nz,www.wdc.govt.nz,www.pncc.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Alcohol licence fees

Look up one council's published schedule, including special licences for
events, managers' certificates and temporary authorities. Run from this
folder. All three commands accept `--json`.

```bash
python3 scripts/cli.py horowhenua
python3 scripts/cli.py whangarei --json
python3 scripts/cli.py palmerston-north --json
```

Whangārei also works with a macron. Keep each `section`, `charge` and
`fee_nzd` together. Application and annual charges use the same category
names. Horowhenua and Palmerston North include renewals and variations in
their application tables and specify annual fees on the licence anniversary.
Whangārei sets several fees by bylaw. Prices can differ across councils.

Include `conditions` (GST and any notes) and `special_conditions` (event
sizes and grouping where supplied). Do not assign a risk band or event
class, decide eligibility or calculate a bill. Other charges may apply.

Cite the council, credit, URL, NZD amount, July–June fee year
(`latest_data`, Pacific/Auckland) and UTC retrieval time. Report `returned`
out of `total` and identify any skipped charges when `partial` is true.
A missing or unreadable fee is unknown. One unpaged schedule per call.
See [source notes](references/source-notes.md).

## Reuse

- [Horowhenua](https://www.horowhenua.govt.nz/General-Pages/Disclaimer-and-Copyright)
  allows printing and downloading a single copy for personal, non-commercial
  use. Acknowledge source and copyright, reproduce accurately and avoid
  derogatory or misleading use. Third-party rights apply.
- [Whangārei](https://www.wdc.govt.nz/Council/About-the-website/Disclaimer-and-copyright)
  limits use to personal, informational, non-commercial purposes. Other
  copying or republication requires permission.
- [Palmerston North](https://www.pncc.govt.nz/SiteInfo/TermsConditions)
  publishes council content under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
  Retain `meta.licence` and identify changes. Fields are selected and
  whitespace normalised. Third-party content and branding have separate terms.

The three councils’ robots.txt files do not exclude the linked fee pages.
