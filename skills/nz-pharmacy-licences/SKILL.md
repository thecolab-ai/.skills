---
name: nz-pharmacy-licences
description: "Look up New Zealand pharmacy premises, legal operators, street addresses and Health NZ districts and regions in Medsafe's monthly Pharmacy Licence Register extract. Excludes individual pharmacists, current licence confirmation, hours and medicine availability."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "health"
  thecolab.source_owner: "Medsafe"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://medsafe.govt.nz/compliance/pharmacy-licence-register.asp"
  thecolab.allowed_domains: "medsafe.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ pharmacy premises and operators

Use the [Medsafe Pharmacy Licence Register](https://medsafe.govt.nz/compliance/pharmacy-licence-register.asp)
to check which trading names, legal entities and addresses appear in
the published extract. From this skill directory run a bounded lookup.

```bash
python3 scripts/cli.py --premises "Bargain Chemist Rotorua" --json
python3 scripts/cli.py --district "Hawke’s Bay" --region Central --json
python3 scripts/cli.py --operator "Wellington Associated"
python3 scripts/cli.py --address Queenstown --limit 2 --json
```

- Supply at least one filter. All must match case-insensitive substrings
  in their respective columns. Accents and quotation marks are ignored and dashes match spaces.
  The legal entity is the pharmacy operator. Preserve the Health NZ
  district and region exactly even if unexpected. Blank regions are
  unknown (`null`). Never infer the region from the address or district.
- Give both source links, register date (`latest_data` from the web
  page), workbook modification time and UTC retrieval time. The page
  date is a calendar day with no stated zone. The workbook timestamp
  can differ and does not establish a newer register date.
- Medsafe describes a monthly release. Always flag `over_31_days`
  when true, using NZ calendar days. Treat the results as historical.
  Exact snapshot date, current licences and trading hours are unknown.
  Refer current status questions to Medicines Control via the register page.
- `rows_checked` covers the full worksheet, `total` counts all matches,
  `returned` counts those shown in workbook order. There is no upstream
  paging. Report `partial` results, `skipped_count` and the worksheet row
  numbers in `skipped`. Unreadable rows make totals lower bounds.
  A search with skipped rows and no verified matches exits 6.
  The display limit is 25 by default and can range from 1 to 100.
- A header-only register with matching sheet and table dimensions exits 0. Licence status remains unknown.
  Invalid input or no match in a populated register exits 2. A miss cannot establish lack of a
  licence. Blocked requests exit 4, network failures 5 and changed or
  incomplete files 6.

[Medsafe copyright](https://medsafe.govt.nz/other/siteinfo.asp#copyright)
allows personal, academic or clinical reuse of this Crown copyright
information with acknowledgement of the Medsafe website. **Commercial
use requires written permission from Medsafe.** See
[source notes](references/source-notes.md).
