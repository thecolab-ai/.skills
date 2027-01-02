---
name: christchurch-venues
description: "Look up a named Christchurch, New Zealand concert, show or match at Venues Ōtautahi venues including One NZ Stadium, Town Hall and Wolfbrook Arena. Find the listing date, headline time, venue and published event information. Includes archived links, no live ticket availability or complete calendar."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "canterbury"
  thecolab.place: "christchurch"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Venues Ōtautahi"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://venuesotautahi.co.nz/sitemap.xml"
  thecolab.allowed_domains: "venuesotautahi.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Christchurch venue listings

Search words in [Venues Ōtautahi event URLs](https://venuesotautahi.co.nz/sitemap.xml)
and use the exact returned slug to read one listing. All search terms must
match as case-insensitive substrings. Apostrophes in names such as Bluey’s can become URL separators.
Titles can differ from URLs. A missing link or unknown slug in a populated sitemap is an error.

```bash
python3 skills/christchurch-venues/scripts/cli.py --search 'crusaders 2027'
python3 skills/christchurch-venues/scripts/cli.py --event crusaders-v-hurricanes-2027
python3 skills/christchurch-venues/scripts/cli.py --event the-food-show
python3 skills/christchurch-venues/scripts/cli.py --event foo-fighters --json
```

Search returns links and page modification dates only, including archived
pages. The sitemap can omit events even when fully read. JSON metadata gives
the indexed and matching counts, latest matching modification date
(`latest_data`), retrieval time in UTC and partial coverage. Report
`skipped_count` and `skipped` for unreadable sitemap entries.

For details, report the venue, headline date and optional time in Christchurch
local time (Pacific/Auckland), **alongside the information panel**. It may
list different gate and performance times, additional dates or presale notes.
Also include `show_information` if a separate Show Information panel gives
sessions. The optional `venue_address` is printed alongside the map.
The start fields are `headline_date` and `headline_time`. A range adds
`headline_end_date` or `headline_end_time` as printed. Keep any separate
`doors_open` header label distinct from the show time. Missing venue,
doors, times, range ends and panels are unknown. Times need not apply
to every day.
A panel with hidden or struck-out details is withheld as unknown.
`headline_date_past` checks the first date only, so a multi-day event may
still be running. The lookup excludes the full description and ticketing sites.
Confirm changes, cancellations and all sessions on the linked page.

The site credits © Venues Ōtautahi. Its [terms](https://venuesotautahi.co.nz/terms-conditions)
link venue hire conditions and privacy information. No open reuse licence
was identified. See [source notes](references/source-notes.md).

A sitemap without event links cannot verify the schedule and exits 6.
