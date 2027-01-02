---
name: au-saleyard-calendar
description: "Find livestock sale dates, printed times and venues on the Saleyards Australia calendar by month, state, postcode, town, yard or sale name. No prices, booking, confirmation of a sale or time zone conversion."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "farming"
  thecolab.source_owner: "Saleyards Australia Limited"
  thecolab.source_type: "community"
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
  thecolab.source_url: "https://saleyardsaustralia.com.au/my-calendar/"
  thecolab.allowed_domains: "saleyardsaustralia.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Saleyards Australia livestock calendar

Read [Saleyards Australia's monthly calendar](https://saleyardsaustralia.com.au/my-calendar/)
for published cattle, sheep and other livestock sales. The site may refuse
requests from outside Australia, including from home connections.

```bash
python3 scripts/cli.py 2027-01 --search Dalby
python3 scripts/cli.py 2027-01 --search SA --json
python3 scripts/cli.py 2027-01 --search "Wagga Wagga" --json
```

Supply a month as YYYY-MM. Omit the search for all listed livestock sales
in that month. A state name or abbreviation matches that state only. Four
digits match a printed postcode. Other searches match part of a title,
yard, street, locality or state. Case, accents, quotes and dash styles
are ignored. Use “and” for a spaced ampersand. Holidays and other event
types are excluded.

Use `--substring` in place of `--search` for the original substring
search across titles, venues, localities and printed states. For example,
`--substring WA` also finds Wagga Wagga. An unfiltered month with no
listed sales returns an empty list when the calendar verifies that outcome.

- Report the calendar date, displayed start, any displayed end, venue,
  street, locality, state, postcode and event link. Nulls mean the
  corresponding detail was absent. **Time zone unconfirmed.** The source includes malformed
  offsets. Do not convert clock times or infer daylight saving.
- Distinguish recurring calendar entries from confirmed auctions. The
  listing does not establish that a sale will proceed or took place.
  Individual update dates are unknown. Include the month, source link,
  retrieval time in UTC and any historical month warning.
- Give matches out of verified sales, total calendar events in the month,
  excluded categories count, any partial warning and skipped entries.
  No match among listed sales in a complete month or invalid input exits 2.
  Blocked access exits 4, network failures 5 and unverifiable data 6.

[© Saleyards Australia Limited](https://saleyardsaustralia.com.au/my-calendar/).
All rights reserved. No open licence or commercial reuse permission identified.
Check permission before reusing or republishing listings.
See [source notes](references/source-notes.md).
