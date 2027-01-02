---
name: nz-university-scholarships
description: "Look up national undergraduate and postgraduate scholarships, fellowships and application rounds listed by Universities New Zealand. Returns directory dates, review notices and scholarship links. Excludes eligibility, applications, live open status and university-specific databases."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "education"
  thecolab.source_owner: "Universities New Zealand – Te Pōkai Tara"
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
  thecolab.source_url: "https://www.universitiesnz.ac.nz/scholarships-and-awards"
  thecolab.allowed_domains: "www.universitiesnz.ac.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Universities New Zealand scholarships

Use the [national directories](https://www.universitiesnz.ac.nz/scholarships-and-awards)
for awards listed by Universities New Zealand – Te Pōkai Tara. Run from
this folder. Leave at least ten seconds between requests per
[robots.txt](https://www.universitiesnz.ac.nz/robots.txt).

```bash
python3 scripts/cli.py undergraduate --name Girdlers
python3 scripts/cli.py postgraduate --json
```

- Omit the name to list one level. A partial title match ignores case,
  punctuation, spaces and macrons. Totals include skipped entries in that
  directory. Report the skipped count and names when partial.
- Quote the award, level, directory link and award link when present.
  Keep all application lines in order with timing notes, review notices and warnings.
  A programme information link is a directory reference only. Do not follow it.
  A round can close in the following year. Preserve TBC and yearless dates
  as given. “This year” has no known reference year.
- The dates are application information as printed, without an assumed
  closing time. The past-date flag compares explicit dates with the
  Pacific/Auckland calendar. The directory update date is unknown.
  Retrieval is UTC. Missing dates do not imply an open round.
- Never decide eligibility, imply current availability, log in or apply.
  These pages give summaries only. Award regulations and individual listings
  may have additional conditions or different dates.

Copyright [Universities New Zealand](https://www.universitiesnz.ac.nz/scholarships-and-awards).
No open licence was found. Report facts with attribution and links.
Its [disclaimer](https://www.universitiesnz.ac.nz/disclaimer) gives no
guarantee of accuracy. See [source notes](references/source-notes.md).

A bare empty directory or other unreadable listing exits 6. Scholarship availability remains unknown.
