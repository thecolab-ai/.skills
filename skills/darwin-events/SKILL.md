---
name: darwin-events
description: "Find City of Darwin public events in Australia's Northern Territory by date, activity, category or venue, including library sessions, workshops and sport. Returns council listings and published times where dates match. No ticketing or live cancellation checks."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "nt"
  thecolab.place: "darwin"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "City of Darwin"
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
  thecolab.source_url: "https://www.darwin.nt.gov.au/community/things-to-do/whats-on"
  thecolab.allowed_domains: "www.darwin.nt.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Darwin events

Use `scripts/cli.py` with Python 3.10+ and network access to look up listings in the [City of Darwin What's On calendar](https://www.darwin.nt.gov.au/community/things-to-do/whats-on).

```bash
python3 scripts/cli.py --days 7
python3 scripts/cli.py --days 7 --find Library --json
```

- Set `--date YYYY-MM-DD` for a specific day, default today in Darwin. Use `--days` for 1 to 7 consecutive calendar days including that day. Past dates are unsupported. Today's listings may include sessions that have already started or finished.
- `--find` matches a case-insensitive substring in the event title, venue address or council category after fetching all pages. A filter miss on a populated, complete calendar exits 2. An explicitly empty council calendar returns zero listings successfully, even with a filter. Neither outcome rules out unlisted events.
- Use `--find "Free Event"` or `--find "School Holidays"` for council tags. Check `categories` before calling an event free. The optional `preview` is a truncated council excerpt and can include age limits or holiday closures. Check the link for full terms.
- Report `listed_date` with the venue and event URL. Times are Darwin ACST (UTC+09:30 year-round). Recurring listings can display a different session's timestamp. Both time fields are null in that case. Do not copy times from other dates.
- Coverage is the council's date-filtered listings only. Multi-day events spanning the boundaries may be omitted. Schedules, availability, holiday exceptions and cancellations need checking on the linked pages. No bookings.
- The council sometimes repeats an event across pages and omits another. For multi-day searches, each date split across pages is fetched separately and replaced with its single-day results. See `meta.rechecked_dates`. Any remaining identical copies or cards with unverifiable dates, times, links or addresses make the result partial. `meta.skipped` names those cards and gives a reason. The total counts verified listings before filtering. Other events could be missing. Conflicting copies are an error.
- `meta` contains the exact calendar URLs, date window, total before filtering, result count and retrieval time in UTC. The calendar gives no update timestamp. If paging breaks or exceeds ten pages, narrow the date range. Errors use exit 2 for input or no match, 4 for blocks, 5 for network errors and 6 for changed, inconsistent or incomplete listings.

The council calendar links its [privacy statement](https://www.darwin.nt.gov.au/council/publications-and-forms/privacy-statement). No explicit reuse licence was found on the calendar. Treat content as copyrighted and check permission before republication. See [source notes](references/source-notes.md).

The site’s robots.txt excludes /search/ and permits the public pages read here.
