---
name: adelaide-festival-centre
description: "Search Adelaide Festival Centre shows in South Australia for venues, listed date ranges and access tags. Look up individual performance dates and times by show slug. No ticket purchases, seat availability or guarantees of access."
license: MIT
metadata:
  thecolab.category: "events"
  thecolab.source_owner: "Adelaide Festival Centre"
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
  thecolab.source_url: "https://www.adelaidefestivalcentre.com.au/whats-on"
  thecolab.allowed_domains: "www.adelaidefestivalcentre.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Adelaide Festival Centre

Use Python 3.10+ with network access and Australia/Adelaide time zone data.
Search [What's On](https://www.adelaidefestivalcentre.com.au/whats-on) before looking up performance times.

```bash
python3 scripts/cli.py search --page 2 --json
python3 scripts/cli.py search Bluey
python3 scripts/cli.py sessions blueys-big-play-the-stage-show-2027 --json
```

- Search uses the venue's keywords, so check the title and venue. Omit the keyword to browse. The programme changes and examples can expire. Each page has up to 12 items, including non-performance listings such as vouchers. Follow `next_page` until null. Only `complete` means all matches are in the current response.
- Use the exact returned slug for `sessions`. This reads the public performance selector only. Some listings have no selector. Dates within a show's range may have no performances. The selector may stop showing past performances while the range still includes them.
- Keep the venue, date and source URL with the results. Times are local to Adelaide (ACST or ACDT). Give UTC retrieval time and state that update time is unknown. Access labels apply to the show listing. Missing labels leave accessibility unknown. Neither ticket availability nor access at a particular performance is confirmed.

[Copyright](https://www.adelaidefestivalcentre.com.au/policies/copyright) permits private or internal organisational use for **non-commercial purposes only** under the site licence. Publication, communication, alteration and commercialisation are outside that grant. Statutory exceptions may apply. Seek permission for wider use. [Ticketing terms](https://www.adelaidefestivalcentre.com.au/policies/terms-conditions) are separate. See [source notes](references/source-notes.md).
