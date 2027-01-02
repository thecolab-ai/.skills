---
name: au-enterprise-agreements
description: "Search Australian Fair Work Commission annual enterprise agreement lists by title or identifier for agreement and print IDs, matter numbers, industries, operative dates and expiry dates. No coverage decisions, current status or pay rates."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "jobs"
  thecolab.source_owner: "Fair Work Commission"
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
  thecolab.source_url: "https://www.fwc.gov.au/work-conditions/enterprise-agreements/find-enterprise-agreement"
  thecolab.allowed_domains: "www.fwc.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "degraded"
  thecolab.maintainer: "@adam91holt"
---

# Fair Work Commission enterprise agreements

Search one [annual agreement list](https://www.fwc.gov.au/work-conditions/enterprise-agreements/find-enterprise-agreement)
from 2021 onward. Use the report year, which may differ from a year in a
title, matter number or date. This site refuses some cloud servers. Run it
from a home connection. The Commission’s robots.txt disallows /search/ and /documents/, including workbook downloads.
Check that your use is allowed.

```bash
python3 skills/au-enterprise-agreements/scripts/cli.py 2026 --title Qantas --limit 2
python3 skills/au-enterprise-agreements/scripts/cli.py 2026 --title Qantas --offset 2 --json
python3 skills/au-enterprise-agreements/scripts/cli.py 2026 --id AG2026/311 --json
```

- Title matching uses a substring ignoring accents, quotes and dash styles.
  Leave parentheses out to treat them as spaces, or include them to
  narrow the search to a printed qualifier such as `(NSW)`.
  ID matching uses the entire
  agreement ID, print ID or matter number. Both ignore case. Report the
  title and version with the identifiers and source link.
- Cite the report period, generation date and UTC retrieval time.
  `latest_data` is the period end. Report dates are calendar dates with no
  stated time zone. A year may cover only part of December. Use
  `next_offset` until null for all matches in sheet order. Limit defaults
  to 10 and accepts 1–50. The file may change between calls.
- When `partial` is true, report `skipped_count` and `skipped`. Counts and
  offsets for matches cover verified rows only.
- Preserve blanks as unknown and quote both dates even when
  `expiry_before_operative` is true. These lists do not establish current
  coverage, termination, employment conditions or pay. A miss in one file
  leaves the agreement unknown.

© Commonwealth of Australia 2026. [Copyright terms](https://www.fwc.gov.au/about-us/legal-and-freedom-information/about-website/copyright) restrict reproduction to unaltered material with notice for personal non-commercial use or use within your organisation, subject to statutory exceptions or specific permission. Third-party rights may apply. No general commercial reuse licence was verified. The CLI selects records and formats dates. See [source notes](references/source-notes.md).
