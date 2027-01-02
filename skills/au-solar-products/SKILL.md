---
name: au-solar-products
description: "Look up Australian solar panel, inverter or battery model numbers, listed approval and expiry dates, capacity or fire-test fields in the Clean Energy Regulator REC Registry upload files. Includes expired rows. Does not verify current CEC approval, suspensions, safety or rebate eligibility."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "Clean Energy Regulator"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://cer.gov.au/schemes/renewable-energy-target/small-scale-renewable-energy-scheme/small-scale-technology-certificates/create-small-scale-technology-certificates"
  thecolab.allowed_domains: "cer.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian solar product model lists

Use the Python 3 standard-library CLI for the Clean Energy Regulator
[REC Registry bulk upload lists and suspension notice](https://cer.gov.au/schemes/renewable-energy-target/small-scale-renewable-energy-scheme/small-scale-technology-certificates/create-small-scale-technology-certificates).
Select `panel`, `inverter` or `battery` and part of the Model Number.
Matching ignores case, accents, quotes, dash style and extra spaces.
Dashes match spaces. A leading or trailing dash still requires a separator.
Use `--literal` to match the printed punctuation and spacing, ignoring case.
A lone hyphen searches for a literal hyphen. Decimal points and plus signs still matter.
Use `--exact` with the whole model including suffixes to exclude variants.
All modes preserve the printed model in results.

```bash
python3 skills/au-solar-products/scripts/cli.py panel Fullblack-01-425
python3 skills/au-solar-products/scripts/cli.py inverter "Force 10.5S"
python3 skills/au-solar-products/scripts/cli.py battery LVL15.4 --json
python3 skills/au-solar-products/scripts/cli.py battery BW-BAT-9.6P --exact --json
```

- **These files include expired entries.** The Clean Energy Council can
  suspend or delist products. Keep the warning and link to CER suspension
  information with results. Current approval, safety, and small-scale
  technology certificate eligibility are unknown.
- Quote the full model including suffixes, company role and all listed
  approval and expiry periods. Dates are day/month/year. A model can
  appear more than once. Keep AC power in kW and nominal and usable
  battery capacity in kWh separate. Preserve Fire Tested as a source field.
- Cite the document update date, CSV URL and UTC retrieval time. Show
  match counts. Use `--offset` with `meta.next_offset` until null for
  more matches. Check `skipped` and `skipped_rows` for unreadable or
  repeated records even when paging is finished. See [source notes](references/source-notes.md).

Based on Clean Energy Regulator material licensed under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Results are
filtered and reformatted. Fixtures are extracts. [CER copyright](https://cer.gov.au/about-us/our-policies/copyright)
excludes branding, artwork and third-party material. Do not display direct
page copies on other sites. Credit CER, avoid implied endorsement, do not
use the website solely for commercial practices and observe its government
policy and public interest conditions.

CER robots.txt excludes search URLs. These lookups read published data directly.
