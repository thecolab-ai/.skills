---
name: au-dialysis-units
description: "Find Australian dialysis units in Kidney Health Australia’s directory by name, suburb, state, postcode or public/private listing. Returns published addresses, phone and fax numbers. No bookings, holiday dialysis availability or medical advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "health"
  thecolab.source_owner: "Kidney Health Australia"
  thecolab.source_type: "community"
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
  thecolab.source_url: "https://kidney.org.au/ways-we-help/find-a-dialysis-unit/"
  thecolab.allowed_domains: "kidney.org.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian dialysis units

Look up [Kidney Health Australia’s map](https://kidney.org.au/ways-we-help/find-a-dialysis-unit/)
from this skill folder.

```bash
python3 scripts/cli.py --name "Cairns Hospital"
python3 scripts/cli.py --state NT --suburb Tiwi --json
python3 scripts/cli.py --type private --postcode 3002
```

Omit filters for the full single-file directory. Filters combine. Name
matches a substring, suburb and four-digit postcode match exactly, and
state accepts a full name or Australian postal abbreviation. Text ignores case. Use
`--type public` or `--type private` for the map's own classifications.
These describe listings, not funding eligibility.

Report the name, source type label, address and phone exactly as listed.
The optional `fax` comes from the directory file. Label it separately
and never substitute it for a missing phone.
Keep entries separate even at one address, as phone numbers may differ.
The directory also lists related services such as training and support.
**A listing does not establish treatment capacity.** Kidney Health Australia
warns that many units do not accept holiday dialysis patients.

Give the [data URL](https://kidney.org.au/wp-content/uploads/dialysis-centre/locations_info.json),
UTC retrieval time and match count out of total records. The file is
undated. Current contact details are unverified. Report unknown fields,
including missing postcodes that may affect a search, and skipped entries
when `meta.partial` is true. Do not invent missing area codes or digits.
An empty directory cannot be verified and exits 6. Exit 2 indicates bad input or no match in a populated directory, 4 blocked, 5 network failure,
6 unverifiable data or inconclusive search.

© Kidney Health Australia. Its [terms](https://kidney.org.au/about-us/terms-conditions/)
require permission or appropriate referencing. Cite Kidney Health Australia
and link to the map when quoting. No open licence identified.
See [source notes](references/source-notes.md).
