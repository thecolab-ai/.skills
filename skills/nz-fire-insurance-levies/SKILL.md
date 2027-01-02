---
name: nz-fire-insurance-levies
description: "Look up New Zealand annual Fire and Emergency insurance levies for residential property, household contents, motor vehicles, forests and livestock under SL 2024/255. Gives published rates, caps and GST basis. Excludes mixed use, general commercial rates and policy calculations."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Parliamentary Counsel Office"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.legislation.govt.nz/secondary-legislation/pco-drafted/2024/255/en/latest/"
  thecolab.allowed_domains: "www.legislation.govt.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Fire and Emergency levies

Read [SL 2024/255](https://www.legislation.govt.nz/secondary-legislation/pco-drafted/2024/255/en/latest/)
for the annual amounts in regulations 5, 7, 8, 10 and 11. The site can return
an empty page on cloud servers. Run from a home connection.

```bash
python3 skills/nz-fire-insurance-levies/scripts/cli.py
python3 skills/nz-fire-insurance-levies/scripts/cli.py --property household --json
```

- Omit the filter for all five categories. Choose `vehicle` for motor
  vehicle insurance. Use `residential`, `household`, `forest` or `livestock`
  for the specified property under fire insurance. `"motor vehicle"` and
  `contents` also work. No mixed-use, contract works or general commercial
  rates. This lookup does not classify policies or apply exemptions, timing rules or adjustments.
- Quote the annual motor vehicle amount in NZD per vehicle. Quote property
  rates in **cents per NZD 100 of the sum insured** and preserve the annual
  NZD cap with its per-dwelling wording where given. Forest and livestock
  clauses state no cap. Leave the cap fields null. All figures exclude GST.
- State the regulation link, NZ commencement (regulation 2), legislation
  version date (`meta.latest_data`) and UTC retrieval time. The version
  date may precede commencement. Check the applicable version for an older
  policy. Report any skipped provisions and mark the answer partial.

[PCO copyright](https://www.legislation.govt.nz/copyright/) states that
New Zealand legislation has no copyright. Separate rights can apply to
material incorporated by reference. Other site content is generally Crown
copyright CC BY. Attribute the source and preserve context.
[Terms](https://www.legislation.govt.nz/terms-of-use/) explain the status
of website aids. See [source notes](references/source-notes.md).

Run `scripts/test_contract.py` with Python for offline checks or
`scripts/smoke_test.py` for fixtures and one live request.

Missing or unreadable rate paragraphs make the listing partial. A requested rate that cannot be verified exits 6.
