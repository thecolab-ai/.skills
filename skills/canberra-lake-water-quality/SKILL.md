---
name: canberra-lake-water-quality
description: "Check Canberra, Australia Lake Burley Griffin weekly water quality notices from the National Capital Authority. Find the published beach status and comments by location, sampling date and update date. No live conditions, swimming advice or other ACT lakes."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "environment"
  thecolab.source_owner: "National Capital Authority"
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
  thecolab.source_url: "https://www.nca.gov.au/environment/lake-burley-griffin/water-quality"
  thecolab.allowed_domains: "www.nca.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Lake Burley Griffin water quality notices

Read the [National Capital Authority weekly report](https://www.nca.gov.au/environment/lake-burley-griffin/water-quality)
from the skill folder. List all notices or match one location exactly,
ignoring case.

```sh
python3 scripts/cli.py
python3 scripts/cli.py --location "Yarralumla Beach" --json
```

Include the sample date (`meta.sample_date`), publication update
(`meta.latest_data`), UTC retrieval time, source URL and report summary.
These are Canberra calendar dates (Australia/Sydney, AEST or AEDT).
Return the listed beach status and comments together, retaining their
wording. This weekly report cannot establish current conditions. Never
infer swimming safety or extend one location's status to another.
Excludes other ACT waterways, laboratory counts and separate alerts.

The JSON `results` use `location`, `beach_status` and `comments`.
`meta.total` covers the source table and `returned` counts matches.
Expect one complete page (`paging_complete`). Exit 2 means invalid input
or missing location, 4 blocked or limited, 5 network failure, 6 changed,
inconsistent or overdue data. Updates older than eight days or samples
older than eleven days are rejected.

© Commonwealth of Australia 2014. Retain the [copyright notice](https://www.nca.gov.au/copyright).
The NCA permits unaltered copies with the notice for personal non-commercial
use or use within an organisation. Other rights are reserved except where
permitted by law. See [source notes](references/source-notes.md).
