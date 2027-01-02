---
name: au-passport-fees-nz
description: "Look up Australian passport costs in New Zealand, including published AUD and NZD application fees, overseas surcharges, totals by age group and other travel document fees. Excludes applications in Australia, currency conversion and eligibility."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz,au"
  thecolab.region: "national"
  thecolab.category: "government"
  thecolab.source_owner: "Australian High Commission, New Zealand (Department of Foreign Affairs and Trade)"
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
  thecolab.source_url: "https://newzealand.embassy.gov.au/wltn/passportfees.html"
  thecolab.allowed_domains: "newzealand.embassy.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian passport fees in New Zealand

Use the [Australian High Commission fee schedule](https://newzealand.embassy.gov.au/wltn/passportfees.html)
for applications in New Zealand. Run from this skill folder.

```bash
python3 scripts/cli.py --document child-16-17
python3 scripts/cli.py --document emergency --json
```

Omit `--document` for both tables. Accepted labels are `adult`, `child-16-17`,
`child-0-15`, `senior`, `replacement`, `emergency`, `document-of-identity`,
`certificate-of-identity` and `convention`.

Spaces and dash variants in document labels are accepted. If `meta.partial`,
give `skipped_count` and `skipped`. Fees for skipped documents are unknown.

- Quote the full document label and conditions. Each line contains
  Australian dollars (`aud`) and New Zealand dollars (`nzd`) as published.
- Keep the application fee, overseas surcharge and published total together.
  A null surcharge or total means the schedule gives no separate figure.
  Never add the surcharge again, convert currencies or infer a missing price.
- Include the source URL, schedule date (`meta.latest_data`), UTC retrieval
  time, returned count and total documents. Exclude eligibility judgments,
  payment instructions and applications outside New Zealand.

Credit **Department of Foreign Affairs and Trade website – www.dfat.gov.au**
and note any filtering or regrouping. The High Commission links to the
[DFAT copyright notice](https://www.dfat.gov.au/about-us/about-this-website/copyright),
which specifies [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
except for the Commonwealth Coat of Arms and material marked otherwise.

See [source notes](references/source-notes.md) for parsing and error handling.
Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for one live
page. JSON uses `scripts/provenance.py`.
