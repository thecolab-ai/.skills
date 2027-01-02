---
name: nz-legal-aid-statistics
description: "Count New Zealand legal aid grants and spending by June year, from Ministry of Justice tables. Gives criminal, family, civil and Waitangi Tribunal grants for the country or a region, what was spent nationally on each type, and grants by the applicant's age or gender. Use for how many legal aid grants were made in Auckland, or what legal aid costs a year. Not for who qualifies, how to apply, finding a lawyer, spending by region, payments to law firms, or duty lawyer and Public Defence Service costs."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "government"
  thecolab.source_owner: "Ministry of Justice"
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
  thecolab.source_url: "https://figure.nz/table/ExQyzzwnd1vXSSio"
  thecolab.allowed_domains: "figure.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# New Zealand legal aid statistics

Legal aid grants and spending in years ended 30 June, from 2016, read with `scripts/cli.py`.

```bash
python3 scripts/cli.py grants
python3 scripts/cli.py grants --region Auckland --type criminal --year all
python3 scripts/cli.py grants --region all --type family
python3 scripts/cli.py spending
python3 scripts/cli.py spending --type total --year 2016-2025
python3 scripts/cli.py breakdown --by age --type family
python3 scripts/cli.py breakdown --by gender --type criminal --json
```

- `--type`: `criminal`, `family`, `civil`, `waitangi`, `total` or `all` (default, one row each).
- `--year`: `latest` (default), `all`, `2025` or `2016-2025`. A year is named by the June it ends in, so `2024/25` is 2025.
- `--region all` gives every region. An unknown region returns an error listing the names.
- Every command takes `--json`.

## Reading the answer

- **A region is where the lawyer is based**, not where the applicant lives. Tasman is not a separate region here.
- **Some grants have no region.** They are under `No Region`: 8,781 of 63,647 criminal grants in 2025. Say so when quoting a
  region's criminal grants.
- **Grants are not people.** Someone with three grants counts three times.
- **Criminal figures leave out the Public Defence Service**, so they are not all publicly funded defence.
- Spending also leaves out the Duty Lawyer service, Police Detention Legal Assistance and the Family Legal Advice Service. It is
  published for New Zealand only, and the source does not say whether it includes GST.
- Application forms stopped asking for gender in late 2017, so many later grants are `Unknown`.
- A `STALE` warning means a newer year was due: pass it on.

## Source and terms

Ministry of Justice data, republished by Figure.NZ under CC BY 4.0. Credit both. Each answer gives the table link, edition,
release date and retrieval time. The first command takes about 8 seconds because figure.nz asks for a pause between requests.

`references/source-notes.md` covers addresses, terms, the cache and error codes. Run `scripts/test_contract.py` for the
offline checks and `scripts/smoke_test.py` for a live one.
