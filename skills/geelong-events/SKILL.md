---
name: geelong-events
description: "Search the City of Greater Geelong event calendar in Victoria, Australia by keyword. Get listed dates, times, venues, costs and facilities for festivals, markets, performances and community events. No tickets, live availability or confirmation of cancellations."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "vic"
  thecolab.place: "geelong"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "City of Greater Geelong"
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
  thecolab.source_url: "https://www.geelongcity.vic.gov.au/whats-happening/events"
  thecolab.allowed_domains: "www.geelongcity.vic.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Greater Geelong events

Search [the council calendar](https://www.geelongcity.vic.gov.au/whats-happening/events)
and use the returned `slug` to read a listed event's Where and When sections.
The calendar can refuse connections from outside Australia, including
some home connections. Use an Australian connection if access is refused.

```bash
python3 scripts/cli.py search fireworks
python3 scripts/cli.py search geelong --page 2 --json
python3 scripts/cli.py event new-years-eve-fireworks --json
```

- Search folds case and accents, removes quotes and treats dashes as
  spaces before requesting the council's keyword search. Use `--literal`
  to send the original keyword, including punctuation, as in `search catch-ups --literal`.
  The council may return different cards. Keep the same option on later pages.
  Results may match text outside the title. Pages start at 1.
  Follow `next_page` until null for
  all listings. Report page, pages and returned counts. For multiple
  pages the exact total is unknown and each page is partial, including
  the final one. The order can change between requests.
- On a single page, `total` includes skipped cards. Report `skipped_count`
  and `skipped` for any unreadable or repeated cards. If cards for one
  slug disagree, all conflicting cards are omitted. A partial page can
  still have a valid next page.
- Event details include `cost`, `categories` and `facilities` as lists
  of published labels. Null means unknown. Keep price conditions intact.
- Preserve published dates and times as printed, local to Australia/Melbourne.
  Cards can omit years, venues and individual sessions. Never infer them.
  The event page must have a year in its schedule. Old events can disappear
  or remain online. A listing does not confirm that an event is running.
- For recurring events, `when` includes sessions in the HTML, even those
  initially collapsed. If the page offers more dates, `meta.partial` is
  true and `meta.paging_complete` is false. Include the warning in
  `meta.note` and link to the event page for the full schedule.
- Credit the council and include the event URL. Search is undated. Event
  pages give a relative update label. Keep that label with the UTC
  retrieval time. Exit 2 means invalid input or a page past the end.

## Access and terms

[City of Greater Geelong terms](https://www.geelongcity.vic.gov.au/council/council-and-organisation/using-website/terms-and-conditions)
restrict use to personal or internal purposes. Users must be 18 or older
and able to contract in Australia. No commercial use, modification or
third-party distribution. Retain proprietary notices. Copyright belongs to
the council or the relevant owner. See [source notes](references/source-notes.md).

A verified empty listing exits 0. No events listed for this search. Other dates unknown.
