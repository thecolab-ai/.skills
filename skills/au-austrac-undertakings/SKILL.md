---
name: au-austrac-undertakings
description: "Search Australia's AUSTRAC enforceable undertakings by organisation or ongoing and concluded lists. Returns year commenced and PDF links, excluding court cases, infringement notices and current compliance judgements."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "law-and-safety"
  thecolab.source_owner: "AUSTRAC"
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
  thecolab.source_url: "https://www.austrac.gov.au/about-us/record-our-actions/enforcement-actions-taken/enforceable-undertakings"
  thecolab.allowed_domains: "www.austrac.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# AUSTRAC enforceable undertakings

Use Python 3.10+ and network access from the repository root. Read both
tables on the [AUSTRAC page](https://www.austrac.gov.au/about-us/record-our-actions/enforcement-actions-taken/enforceable-undertakings)
in one request. The CLI returns links without opening PDFs.

```bash
python3 skills/au-austrac-undertakings/scripts/cli.py --section ongoing
python3 skills/au-austrac-undertakings/scripts/cli.py --name "Custom House" --json
python3 skills/au-austrac-undertakings/scripts/cli.py --section concluded --name PayPal --json
```

Omit both filters to list all entries. Name matching uses a case-insensitive
substring. Matching tolerates macrons, quotes, dashes, brackets, commas
and full stops. “And” also matches “&”. Report the full organisation wording, including any variation,
section (ongoing or concluded), commencement year, PDF link and published file size for each
match. Keep repeated entries separate. The year gives no conclusion date.
The section reflects AUSTRAC's published grouping at the page update.
It cannot establish present compliance or legal standing.

Include the page link, `latest_data` (page edit date), UTC retrieval time
and `total` matching entries. Report any partial coverage and skipped row
positions and labels, including those outside the filter. No match or invalid input
exits 2, access blocks 4, connection failures 5 and unverifiable responses 6.
See [source notes](references/source-notes.md).

© AUSTRAC for the Commonwealth of Australia 2026.
[CC BY 4.0 with exceptions](https://www.austrac.gov.au/copyright) for the
AUSTRAC logo, Commonwealth Coat of Arms and third-party material. Results
and fixture excerpts are filtered and reformatted. Do not imply endorsement.

AUSTRAC’s robots.txt leaves the public register page open to general crawlers.
