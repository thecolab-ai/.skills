---
name: nz-ap-shows
description: "Find New Zealand A&P shows and other Royal Agricultural Society calendar events by month, town or title, with listed dates, venue, address, category and published NAIT number. No entry, gate times, live status or results."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Royal Agricultural Society of New Zealand"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.ras.org.nz/events/"
  thecolab.allowed_domains: "www.ras.org.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# A&P shows in New Zealand

Look up one month in the [Royal Agricultural Society calendar](https://www.ras.org.nz/events/).
Run from the repository root.

```bash
python3 skills/nz-ap-shows/scripts/cli.py 2027-01 --search Buller --json
python3 skills/nz-ap-shows/scripts/cli.py 2027-02 --search Gore
python3 skills/nz-ap-shows/scripts/cli.py 2027-03 --search "Rai Valley" --json
```

Use YYYY-MM. Omit search for all published events in that month, including
events outside the A&P Show category. Search matches part of a title, town,
venue, address, postcode, NAIT number or category. It ignores case, macrons,
quote and dash variants and spacing around &. Give the occurrence dates,
location, listing link and warnings. Missing venue fields are unknown.
Only published venue records contribute to results and search matches.

Treat a NO SHOW title as a notice. Never count its calendar dates as a scheduled show.
Use the API dates as published and flag any local/UTC conflict. The calendar mixes Pacific/Auckland with fixed
UTC offsets. Times are omitted because offsets can disagree with daylight
saving and the listed hours may be placeholders. A recurring listing can
have an old year in the title or URL. Keep that warning and do not claim
that an edition, cancellation or opening time is confirmed.

JSON includes `results` and `meta` with monthly count, returned count,
source URL, UTC retrieval time and latest matching record revision in UTC
(`latest_data`). Coverage is partial. `listed` includes malformed entries. Report `skipped`
and `skipped_names` when nonzero. Invalid filters and unmatched searches on
a complete populated month exit 2. Access and network failures exit 4 or 5.
Unverified responses, extra pages and misses with skipped rows exit 6. Report failures as unknown. Records older than 180 days and
past dates carry warnings.

© RAS New Zealand. The [rules and policies](https://www.ras.org.nz/about/our-rules-regulations-and-policies/)
and calendar showed no open licence or commercial reuse grant. Link to the
source and check permission before redistribution. See [source notes](references/source-notes.md).

A verified empty listing exits 0. No shows listed for this month. Other events unknown.
