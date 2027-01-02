---
name: au-kennards-hire
description: "Find Kennards Hire branch links in Australia and check their addresses, weekly trading hours and dated public holiday exceptions. No equipment availability, bookings or hire quotes."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Kennards Hire"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "au-commercial-web"
  thecolab.source_url: "https://www.kennards.com.au/branch"
  thecolab.allowed_domains: "www.kennards.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Kennards Hire Australian branch hours

Use for personal reference or to inform others. Search for words in a
[branch](https://www.kennards.com.au/branch) link, then use an exact
slug from the results.

```bash
python3 skills/au-kennards-hire/scripts/cli.py search Brisbane --json
python3 skills/au-kennards-hire/scripts/cli.py hours east-brisbane
python3 skills/au-kennards-hire/scripts/cli.py hours albury --json
python3 skills/au-kennards-hire/scripts/cli.py hours access-sydney
```

Search accepts a slug fragment or whole words in any order, including
`Sydney Access` and `St. Mary’s`. Report any `skipped_count` and `skipped`
entries from a partial sitemap. Matching links may
include specialist depots and non-retail sites. No postcode or proximity
lookup. Some distribution centres publish no address. Report it as
unknown (JSON null with partial true). Do not assume public access.
Hours reads a single page. The optional phone number must also appear
on the visible page. Keep exact branch, address and local
weekday hours together with all dated exceptions. Report any skipped
weekday as unknown (null), never closed. Notices can include past
dates. Missing exceptions are unknown. No current opening determination,
after-hours access, equipment availability, hire prices or bookings.

JSON meta reports source URL, UTC retrieval time, returned count and
paging completion. Search includes the total branch links checked. No
schedule update date is given. Dates of holiday notices and times are
branch local. Exit 2 covers unmatched inputs and missing branches, 4
blocked or limited access, 5 network failure and 6 changed or incomplete
source pages.

[Kennards disclaimers](https://www.kennards.com.au/disclaimers) allow
downloads for personal use or informing others. Reproduction or modification
requires express written permission. Accuracy is not guaranteed. See
[source notes](references/source-notes.md).
