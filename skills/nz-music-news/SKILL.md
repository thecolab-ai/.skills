---
name: nz-music-news
description: "Find New Zealand music release and tour news from Muzic.NZ by headline or page. Returns dated announcement links, excluding article text, release calendars, gig times and ticket availability."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Muzic.NZ"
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
  thecolab.source_url: "https://www.muzic.nz/news-category/release/"
  thecolab.allowed_domains: "www.muzic.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# New Zealand music announcements

Read one page of Muzic.NZ's [release news](https://www.muzic.nz/news-category/release/)
or [tour news](https://www.muzic.nz/news-category/ontour/). Some cloud
requests receive HTTP 403. Use a home connection if refused.

```sh
python3 skills/nz-music-news/scripts/cli.py release --json
python3 skills/nz-music-news/scripts/cli.py release --page 2 --json
python3 skills/nz-music-news/scripts/cli.py ontour --query festival
```

- Start at page 1. Follow `next_page` for older items. `--query` matches
  a headline fragment on the selected page only, ignoring case, accents
  and punctuation. A missing match on that page leaves other pages unchecked.
- Cite Muzic.NZ, headline, story URL, publication date, archive page and
  UTC retrieval time. Dates have day precision and no stated time zone.
  Categories may include international acts and other music news. The
  announcement date alone does not establish a release or concert date.
- Report the page number, pages, matched and page counts. The archive
  can shift while browsing. No article text or ticket checks.

[Terms](https://www.muzic.nz/terms/) reserve text and images to their
respective owners. No open licence is stated. Link to the original and
obtain permission for republication or commercial reuse.
See [source notes](references/source-notes.md).

Muzic robots.txt excludes /search/, which this lookup avoids.
