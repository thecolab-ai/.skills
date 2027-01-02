---
name: qld-concessions
description: "Search the Queensland, Australia Concessions Finder snapshot for scheme names, eligibility wording and more-information links across housing, transport, education, utilities and other support. Excludes current rates, personal eligibility decisions and applications."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.category: "community-and-support"
  thecolab.source_owner: "Queensland Government, Communities, Housing and Digital Economy"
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
  thecolab.source_url: "https://www.data.qld.gov.au/dataset/concessions-finder"
  thecolab.allowed_domains: "www.data.qld.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Queensland Concessions Finder

Read the dated [Save Me Money directory](https://www.data.qld.gov.au/dataset/concessions-finder)
from this folder with Python 3.10+ and internet access.

```bash
python3 scripts/cli.py --search dental
python3 scripts/cli.py --id 98034 --json
python3 scripts/cli.py --search "boarding" --id 98002
```

- Search for a case-insensitive fragment within a title, purpose or
  eligibility description. Combine with an exact numeric service ID.
  Omit filters for the full directory. Keep rows with the same scheme
  name separate, as the audience or conditions can differ.
- Lead with the snapshot date and stale warnings. The 29 June 2026
  snapshot contains older electricity and gas amounts, including in
  the titles. Use the [rebate page](https://www.qld.gov.au/community/cost-of-living-support/concessions/energy-concessions/electricity-gas-rebates)
  for those rates. Never present directory amounts as current.
- Give the programme and sub-programme, service ID, stated purpose,
  eligibility wording and more-information links together. Preserve
  conditions. Assume AUD. Missing eligibility, dates and status are
  unknown. No personal assessment, entitlement calculation, application
  or check that a programme is open.
- Cite the publisher and directory URL, CSV modification date, UTC
  retrieval, returned and total rows. Report partial files, including
  empty service IDs and other skipped rows. No match cannot establish
  absence of support.

Queensland Government, Communities, Housing and Digital Economy provides
the file under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Credit the publisher and identify filtering and reformatting.
[robots.txt](https://www.data.qld.gov.au/robots.txt) disallows automated
access to the API path. Check that your use is allowed.
See [source notes](references/source-notes.md).

The portal’s robots.txt excludes /api/ and temporary attachment paths from crawling and asks for 10 seconds between requests.
