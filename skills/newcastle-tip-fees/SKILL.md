---
name: newcastle-tip-fees
description: "Look up Summerhill tip fees in Newcastle NSW, Australia by waste type, including per-tonne rates, minimum charges, item fees and household concessions. Does not calculate a bill or confirm acceptance."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.place: "newcastle"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "City of Newcastle"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://newcastle.nsw.gov.au/residents-and-community/waste-and-recycling/summerhill-waste-management-centre/fees-and-payment"
  thecolab.allowed_domains: "newcastle.nsw.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Summerhill Waste Management Centre fees

Run from this directory with Python 3.10+ and internet access.

```bash
python3 scripts/cli.py --waste "Gas Bottles"
python3 scripts/cli.py --waste e-waste --json
```

Omit the filter for all four [City of Newcastle fee tables](https://newcastle.nsw.gov.au/residents-and-community/waste-and-recycling/summerhill-waste-management-centre/fees-and-payment).
Search ignores case and matches any part of the waste description or
per-item price text. Direct label matches precede mentions in descriptions,
including exclusions. Read each whole row. Common terms include `car battery`
(lead acid/car), `green waste` (garden organics) and `ewaste` (electrical
waste). Keep the council's actual label and restrictions with each result.

Report the financial year, assumed AUD, GST inclusion, minimum charge,
rate unit and applicable conditions in `meta.conditions`. Keep ^ and *
with their footnotes. Keep household and commercial prices separate.
Item charges can be additional to weight charges. The table gives no
quote, acceptance decision or guarantee that a free service applies.
Flag telephone discrepancies. Do not rely on an unverified number.

Include source, UTC retrieval time, returned and total waste entries,
skipped entries and missing or renamed categories. The financial year
runs July to June in Australia/Sydney time. The page has no revision date.

© City of Newcastle. The [Council disclaimer](https://newcastle.nsw.gov.au/disclaimer)
applies. No open licence was identified. Check permission for reuse.
See [source notes](references/source-notes.md).

Robots.txt excludes /search/ and /search? URLs, which this lookup does not use.
