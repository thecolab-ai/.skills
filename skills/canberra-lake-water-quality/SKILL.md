---
name: canberra-lake-water-quality
description: "Check Canberra, Australia Lake Burley Griffin weekly water quality notices from the National Capital Authority. Find the published beach status and comments by location, sampling date and update date. No live conditions, swimming advice or other ACT lakes."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "act"
  thecolab.place: "canberra"
  thecolab.category: "environment-and-weather"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.nca.gov.au/environment/lake-burley-griffin/water-quality"
  thecolab.allowed_domains: "www.nca.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Lake Burley Griffin water quality notices

Read the [National Capital Authority weekly report](https://www.nca.gov.au/environment/lake-burley-griffin/water-quality)
from the skill folder. Exact location names take priority. Otherwise
`--location` matches whole words and returns every matching site.
Case, accents, quotes and dash styles are ignored. Keep sites separate,
especially when a short name matches several rows.

```sh
python3 scripts/cli.py
python3 scripts/cli.py --location "Yarralumla Beach" --json
python3 scripts/cli.py --location "Weston Park" --json
```

Include the sample date (`meta.sample_date`), publication update
(`meta.latest_data`), UTC retrieval time, source URL and report summary.
These are Canberra calendar dates (Australia/Sydney, AEST or AEDT).
Return the listed beach status and comments together, retaining their
wording. If partial, quote the notice naming any skipped locations and
those with unknown comments. A blank comment does not rule out restrictions.
This weekly report cannot establish current conditions. Never
infer swimming safety or extend one location's status to another.
Excludes other ACT waterways, laboratory counts and separate alerts.

The JSON `results` use `location`, `beach_status` and `comments`.
`meta.total` covers the source table and `returned` counts matches.
Expect one complete page (`paging_complete`). Exit 2 means invalid input
or no match in a populated report, 3 missing time zone data, 4 blocked or limited, 5 network failure, 6 changed or
inconsistent data. Updates older than eight days or samples
older than eleven days trigger a warning in `meta.notice`. Quote it with the result.

© Commonwealth of Australia 2014. Retain the [copyright notice](https://www.nca.gov.au/copyright).
The NCA permits unaltered copies with the notice for personal non-commercial
use or use within an organisation. Other rights are reserved except where
permitted by law. See [source notes](references/source-notes.md).

The NCA’s robots.txt leaves the public lake report open to general crawlers.
