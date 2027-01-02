---
name: gold-coast-water-outages
description: "Look up water and sewerage outages in Gold Coast, Queensland, Australia. Find planned and unplanned interruptions by suburb, affected streets, listed time windows and job references. Cannot confirm supply to a particular property."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.place: "gold-coast"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "City of Gold Coast"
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
  thecolab.source_url: "https://www.goldcoast.qld.gov.au/Services/Emergencies-disasters-outages/City-alerts"
  thecolab.allowed_domains: "www.goldcoast.qld.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Gold Coast water and sewerage outages

Use the City of Gold Coast [City alerts](https://www.goldcoast.qld.gov.au/Services/Emergencies-disasters-outages/City-alerts)
water, sewerage and recycled water listing. Run from the skill folder.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --suburb Southport
python3 scripts/cli.py --reference 1001429673 --street Shirley --json
```

Combine exact suburb and reference filters with a street name fragment.
Matching ignores case, accents, quotes and dash styles. Omit filters to
see all notices. Example jobs may expire. A miss on a nonempty listing
exits 2, or 6 if any notices were unreadable. Supply remains unknown.

- Quote the streets, street number if present, type, reference and time window
  **with any additional message**. Work can exclude weekends or holidays.
  Several streets can share a job reference. Counts refer to notices.
  A `map_url`, where listed, links to the council's pin on Google Maps.
  The pin cannot establish the affected area. The CLI never follows it.
- Times use Queensland AEST (UTC+10 year round). An ended window is marked
  `window_ended`. The City gives no feed timestamp here. Neither a listed
  window nor its end confirms an outage or restoration at a particular address.
- JSON includes the source URL, UTC retrieval time, total and matched notices,
  pages and paging completion. If `partial`, give `skipped_count` and the
  notice titles, positions and reasons in `skipped`. The total includes
  unreadable notices. See [source notes](references/source-notes.md)
  for failure handling and tests.

## Reuse

[Council terms of use](https://www.goldcoast.qld.gov.au/Terms-of-Use) restrict material
to personal or educational information purposes and prohibit commercial use,
including derivatives. Retain the copyright notice on copies. Do not present
modified material as Council material without prior written permission.
The open data licence for separate open data sites does not apply here.

© Copyright, Council of the City of Gold Coast (Council) unless stated otherwise.

A confirmed empty alerts list exits 0. Supply status remains unknown.
