---
name: hobart-theatre-royal
description: "Find shows and individual performance dates and times in Theatre Royal Hobart’s programme in Tasmania, Australia. Match titles, venues or production credits one page at a time. Includes show links. No prices, availability or bookings."
license: MIT
compatibility: "Requires Python 3.10+, system timezone data and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "tas"
  thecolab.place: "hobart"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Theatre Royal Hobart"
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
  thecolab.pack: "au-commercial-web"
  thecolab.source_url: "https://www.theatreroyal.com.au/what-s-on"
  thecolab.allowed_domains: "www.theatreroyal.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Theatre Royal Hobart programme

Read one [What's On](https://www.theatreroyal.com.au/what-s-on) page, including shows at venues beyond the main theatre. Page numbers start at 1.

```bash
python3 skills/hobart-theatre-royal/scripts/cli.py --json
python3 skills/hobart-theatre-royal/scripts/cli.py --page 4
python3 skills/hobart-theatre-royal/scripts/cli.py --page 3 --match "Son de la Montana" --json
```

With `--json`, report the source URL, publisher, UTC retrieval time, `page`, `total_pages` and `returned` count from `meta`. For multiple pages `paging_complete` is false. Use `next_page` until null when more shows are needed. There is no published total show count or page update time. `latest_data` is the latest performance date returned, if any.

`--match` looks for part of a title, venue or production credit on the requested page. It ignores case, accents, quote styles and dash variants. For a programme-wide question, start at page 1 and follow `next_page` even when a page has zero matches. `meta.page_show_count` counts verified shows before filtering. Keep the published spelling and wording of `production_company`, which can include “presents”.

When a page is partial, include the skipped count and named listings in the warning. Do not infer times for unverified shows.

Each result gives the title, venue if stated, date label, individual local performance times (Australia/Hobart with AEST or AEDT offsets) and show URL. Use the individual times, since runs can skip days. Some sessions may have passed. Null venue means unknown. Programme changes, cancellations, ticket availability and prices are outside this lookup.

© Theatre Royal Hobart. The [terms of service](https://www.theatreroyal.com.au/terms-service) cover sales and entry and allow the advertised programme to change. No open licence for listings is stated. Link to the original and check permission before reuse. See [source notes](references/source-notes.md).

Theatre Royal robots.txt excludes /search/ from crawling, while this lookup reads the programme.
