---
name: gold-coast-sports-fields
description: "Look up City of Gold Coast sports field closures in Queensland, Australia, by park name. Get the dated council wording about rain, junior use, individual field exceptions and renovations. Personal or educational information only. No live play decision or bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.place: "gold-coast"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Council of the City of Gold Coast"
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
  thecolab.source_url: "https://www.goldcoast.qld.gov.au/Services/Supporting-our-community/Community-group-hub/Sports-Club-Hub/Sports-field-closures"
  thecolab.allowed_domains: "www.goldcoast.qld.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Gold Coast sports field closures

For personal or educational information only. Read the
[City of Gold Coast table](https://www.goldcoast.qld.gov.au/Services/Supporting-our-community/Community-group-hub/Sports-Club-Hub/Sports-field-closures)
from this folder. Supply a park or school name fragment.
Matching ignores case, apostrophes and repeated spaces.
Omit --park for the full single-page table.

~~~bash
python3 scripts/cli.py --park "Coomera"
python3 scripts/cli.py --park "Broadbeach" --json
~~~

- Lead with the council's as-of date and time in Queensland AEST (UTC+10).
  Include the UTC retrieval time, source URL and copyright notice.
  If the weekday conflicts with the date, quote the printed heading and
  the warning. The actual update time is unknown.
  A report from a previous day carries a warning even if still published.
- Preserve the full status including junior-only conditions, exclusions,
  partial closures, renovation wording and any typos. Never interpret a
  missing listing as open or treat a park label as a match decision.
- Council describes wet weather advice as a recommendation. It posts
  changes at 8.30am and 2pm on business days. There are no scheduled
  updates after hours, on public holidays or on weekends. Present
  conditions, inspections and individual game status are unknown.
- State the returned and total row counts and any warnings. Partial means
  rows were skipped. Include their names and reasons. Invalid input or
  no match exits 2, access refusal 4, network failure 5, and a changed
  or inconclusive report 6.

© Copyright, Council of the City of Gold Coast. The
[terms of use](https://www.goldcoast.qld.gov.au/Terms-of-Use) limit use
to personal or educational information, prohibit commercial use including
derivatives and require the copyright notice on copies. Do not present
modified material as Council material without prior written permission.
See [source notes](references/source-notes.md).
