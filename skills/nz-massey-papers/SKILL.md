---
name: nz-massey-papers
description: "Look up Massey University paper offerings in New Zealand by six-digit course code and year. Returns campuses, semester labels, start and end dates and published withdrawal dates. No fees, timetable or enrolment advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "education"
  thecolab.source_owner: "Massey University"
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
  thecolab.source_url: "https://www.massey.ac.nz/study/courses/"
  thecolab.allowed_domains: "www.massey.ac.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Massey University paper dates

From this directory, supply a six-digit paper code and a four-digit offering year.

```bash
python3 scripts/cli.py 159101 2027
python3 scripts/cli.py 227331 2027 --json
```

- Cite the course URL, title, code, year, page modification date if provided
  and UTC retrieval time. The modification date comes from the sitemap.
  The university gives no separate schedule update timestamp.
- Report each location, delivery code and semester label together with its
  administrative start and end, withdrawal without financial penalty and
  final withdrawal. Calendar dates use Pacific/Auckland. No cutoff hour
  is given. Treat dates listed in `past_dates` as historical.
- Include totals, skipped positions and labels, and any partial flag.
  The total covers the full page across years. Separate entries can
  share a location. Never infer class times, refunds or available places.
  [Massey may vary or cancel courses without notice](https://www.massey.ac.nz/about/disclaimer/).
  Confirm with the university before making enrolment decisions.

No match, no published offerings or invalid input exits 2, blocked access
4, network failure 5 and unverifiable data 6.

© Massey University. The [copyright licence](https://www.massey.ac.nz/about/copyright/)
permits download, printing, sharing and reproduction for non-commercial
purposes only, subject to statutory exceptions. Seek permission for other
use unless expressly permitted. See [source notes](references/source-notes.md).
