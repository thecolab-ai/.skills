---
name: sa-walks
description: "Search South Australia’s Walking SA directory by trail name, region and tags such as dog walking or wheelchair access for published distances, durations and links. Excludes closures, directions and safety advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "outdoors"
  thecolab.source_owner: "Walking SA"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.walkingsa.org.au/walk/find-a-place-to-walk-view-all/"
  thecolab.allowed_domains: "www.walkingsa.org.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# South Australian walks

Read [Walking SA’s directory](https://www.walkingsa.org.au/walk/find-a-place-to-walk-view-all/)
from the skill folder. Search case-insensitively within names, parks,
longer trails and regions. Repeat `--tag` to require every specified
filter. Omit filters for all cards on the page.

```bash
python3 scripts/cli.py --place "Deep Creek Circuit"
python3 scripts/cli.py --place "Gepps Cross" --tag dog-friendly --tag wheelchair-accessible --json
```

- Report matches, card count and advertised total together. Coverage is
  partial even when the single page loads fully. At verification the site
  advertised 824 walks but supplied 738 distinct cards.
- Give the walk link, listed distance in km, expanded duration and compact
  card time. Preserve both times when they differ. Null values are unknown.
- Tags are selected directory filters. For instance, `pram-friendly` is
  the site's stroller filter. Never infer permission, accessibility,
  suitability, lack of restrictions or current conditions from tags.
- Give UTC retrieval time. Listing dates and freshness are unknown.
  Walking SA’s [disclaimer](https://www.walkingsa.org.au/disclaimer/)
  says routes are not individually verified and entries may be outdated.

Credit © Walking SA and link to individual entries. No open licence or
commercial reuse grant identified. Check permission for republication.
See [source notes](references/source-notes.md).

Walking SA’s robots.txt excludes two map icons outside this lookup.
