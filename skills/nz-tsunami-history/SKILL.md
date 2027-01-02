---
name: nz-tsunami-history
description: "Find historical New Zealand tsunami reports by place, year, site record ID or source event in the GNS tsunami database. Includes uncertain and rejected reports, inundation and peak-to-trough ranges. Incomplete historical coverage only. No live warnings, evacuation zones or hazard assessments. Personal non-commercial use."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "Earth Sciences New Zealand"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://tsunami.gns.cri.nz/"
  thecolab.allowed_domains: "tsunami.gns.cri.nz,www.gns.cri.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Historical tsunami reports in New Zealand

For personal non-commercial lookup in the [New Zealand Tsunami Database](https://tsunami.gns.cri.nz/).
Coverage is incomplete. At verification the newest site date was 16 June 2019.
**Never use this archive to check for current threats or decide a place is safe.**

```bash
python3 skills/nz-tsunami-history/scripts/cli.py --place Lyttelton --year 1960
python3 skills/nz-tsunami-history/scripts/cli.py --event 111 --json
python3 skills/nz-tsunami-history/scripts/cli.py --record 338 --json
python3 skills/nz-tsunami-history/scripts/cli.py --place Gisborne --year 1947 --json
```

- Combine any of the filters. Place matches a case-insensitive substring
  of the published label, including historical names and default locations.
  Use `--event` for all reports of a source event and `--record` for a single
  site record. These IDs are distinct.
- Year matches the inclusive range of site dates, including uncertain
  ranges. Where the last date is absent only the first year matches.
  Preserve date precision, date notes and certainty. These are published
  calendar dates without a stated time zone. `latest_data` is the latest
  date across the entire readable file. Retrieval time is UTC.
- Report source URL, record and event IDs, place, validity and observation
  flag with its certainty. A listing can be erroneous. False means explicitly
  not observed. Null means unknown. Never infer absence from a missing report.
- Keep tide gauge and observational maximum peak-to-trough bounds separate.
  Both are in metres. Neither measures run-up. Preserve missing bounds as
  unknown, real zeros as zero, and include each measurement's certainty.
- Keep maximum horizontal inundation extent, height above mean sea level
  and height at the inundation limit separate. These three measurements
  use metres. Quote their text bounds, comments and certainty as published.
  A single cell can contain a range or a qualifier. Null means unknown.
  Report any entries in `unavailable_measurements` as unreadable. A missing
  column or invalid certainty leaves that measurement unknown while the
  other observations remain available.
- Report matches, total records and skipped entries. Coverage is always
  partial. An unmatched filter on a fully readable populated file exits 2 with coverage details in JSON.

[Earth Sciences New Zealand copyright](https://www.gns.cri.nz/contact-us/copyright-and-disclaimer/)
allows personal non-commercial downloads. Distribution and commercial use
require express written permission. Do not transmit or store the content in
another site or electronic retrieval system. See [source notes](references/source-notes.md).

The www.gns.cri.nz robots.txt asks for five seconds between requests and excludes Bytespider. The download uses tsunami.gns.cri.nz.

A header without records exits 6. If rows were skipped and none of the readable rows match, the answer is unknown and the command exits 6.
