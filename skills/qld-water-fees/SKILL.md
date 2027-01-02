---
name: qld-water-fees
description: "Check Queensland, Australia water licence, allocation, seasonal assignment, bore driller, harvesting and quarry material fees by description or product ID. Excludes household water bills, totals, eligibility and applications."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "Queensland Department of Local Government, Water and Volunteers"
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
  thecolab.source_url: "https://www.data.qld.gov.au/dataset/rdmw-fees-external-publishing"
  thecolab.allowed_domains: "www.data.qld.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Queensland water and quarry fees

Read the department's [current financial year file](https://www.data.qld.gov.au/dataset/rdmw-fees-external-publishing)
from this directory with Python 3.10+ and internet access.

```bash
python3 scripts/cli.py --item "water licence"
python3 scripts/cli.py --product 7556 --json
python3 scripts/cli.py --item "state quarry material"
```

- Omit filters for the full file. Combine a case-insensitive description
  fragment with an exact product ID. Thousands separators are optional.
- Keep the entire description, printed amount, GST flag and code together.
  Assume AUD. Preserve the rate basis, management area, dates and
  conditions. Some entries refer to surrounding clauses, so include
  related rows when quoting them. Leave unspecified units unknown.
- Distinguish application, renewal and annual charges. A zero fee applies
  only to its listed product. Do not calculate totals, determine eligibility
  or infer fees for unlisted products.
- Cite publisher, dataset, July–June financial year in Queensland
  (AEST, UTC+10), CSV modification date, UTC retrieval, returned and
  total rows and any skips. A missing GST code means unknown.

Queensland Department of Local Government, Water and Volunteers publishes
the data under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Credit the department and identify filtering and whitespace formatting.
[robots.txt](https://www.data.qld.gov.au/robots.txt) disallows automated
access to the API path. Check that your use is allowed.
See [source notes](references/source-notes.md).

The portal’s robots.txt excludes /api/ and temporary attachment paths from crawling and asks for 10 seconds between requests.
