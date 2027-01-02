---
name: au-athletics
description: "Look up Australian Athletics calendar entries for a date range in Australia or overseas, including venue, competition level and published results links. Excludes scores, entry availability and live changes."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Australian Athletics"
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
  thecolab.source_url: "https://www.athletics.com.au/event-calendar/"
  thecolab.allowed_domains: "www.athletics.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian Athletics calendar

From this skill folder, enter a date or an inclusive range of **start
dates** in YYYY-MM-DD. A multi-day meet that began earlier can be absent.
Dates are the calendar's own day labels. No start times or time zones are
supplied. Do not shift dates between Australian states or for overseas events.

```bash
python3 scripts/cli.py 2027-01-28 --through 2027-01-29
python3 scripts/cli.py 2027-01-01 --through 2027-04-30 --page 2 --json
```

- Report the page number, page count, cards returned and source link.
  One request reads one page. Follow `next_page` from page 1 before
  reporting across pages. Multi-page totals are unknown. With 25 cards
  and no navigation, page count and total are unknown too. Report possible
  partial coverage even though `next_page` is null. Respect the site's
  10-second crawl delay between requests.
- A repeated title, venue and date span on this page is flagged. Count
  cards, never assume these are distinct meets. Preserve level as listed
  (WRC world ranking competition, AADP Australian Athletics domestic
  permit, LA Little Athletics).
- Links can point to general calendars or result hubs. Missing or
  malformed links are unknown. No result or registration is verified.
  Report UTC retrieval time and event dates. `latest_data` is the latest
  scheduled end date on this page. Updates and cancellations are unknown.
- Dates with no events exit 6. The site leaves a blank space and prints no
  notice, so an empty calendar looks the same as a failed one. Say the
  calendar could not confirm it. Never report that no meet is on. A changed,
  partial or failed page also exits 6.

Credit [Australian Athletics](https://www.athletics.com.au/event-calendar/).
The calendar footer states © Australian Athletics, all rights reserved.
No open or commercial reuse licence identified. Check permission before
republication. See [source notes](references/source-notes.md).
