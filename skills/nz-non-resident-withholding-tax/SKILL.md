---
name: nz-non-resident-withholding-tax
description: "Look up New Zealand non-resident withholding tax (NRWT) rates by double tax agreement country or territory from Inland Revenue. Includes interest paid to associated persons, dividends, royalties, the rate key and separate additional rates. No treaty eligibility decisions, personal tax advice or calculations."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Inland Revenue"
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
  thecolab.source_url: "https://www.ird.govt.nz/nrwt-rate-for-dta-countries"
  thecolab.allowed_domains: "www.ird.govt.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---
# NZ non-resident withholding tax

Read [IRD's rates by double tax agreement place](https://www.ird.govt.nz/nrwt-rate-for-dta-countries)
for payments to non-residents. For resident rates use nz-resident-withholding-tax.

```bash
python3 skills/nz-non-resident-withholding-tax/scripts/cli.py --place Australia
python3 skills/nz-non-resident-withholding-tax/scripts/cli.py --place "Türkiye" --json
python3 skills/nz-non-resident-withholding-tax/scripts/cli.py --json
```

Use the published name or a whole-name alias such as South Korea, UK, US,
UAE, Turkey or Vietnam. Check the returned IRD name. Case, accents, quotes
and dash variants are ignored. Omit the filter to see every
listed place and the separate additional rates with their three conditions.
Never treat a failed search as proof that an additional rate applies.

Report the full percentages and alternatives, with the definitions in
`meta.rate_key`. Keep the Fiji and Malaysia exception with interest paid
to associated persons. Distinguish cultural copyright royalties from other
royalties. No determination of treaty coverage or individual liability.

`latest_data` is the NZ page update, not an effective date. Retrieval is UTC.
One page, totals count places. If `meta.skipped_count` is present, name the
omissions in `meta.skipped_rows` and report the incomplete coverage. See [source notes](references/source-notes.md).

Output and fixture adapt Inland Revenue material, © Crown copyright,
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
[IRD copyright conditions](https://www.ird.govt.nz/about-this-site/conditions-of-use/copyright)
require accuracy and acknowledgement and prohibit misleading or derogatory use.
Branding, images and third-party material are excluded.
