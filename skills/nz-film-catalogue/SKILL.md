---
name: nz-film-catalogue
description: "Search the New Zealand Film Commission filmography for features, shorts and series, including international productions. Read production year, genre, runtime and listed credits. No age ratings, screenings or verified streaming availability."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "New Zealand Film Commission"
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
  thecolab.source_url: "https://www.nzfilm.co.nz/api/search/films"
  thecolab.allowed_domains: "www.nzfilm.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ Film Commission filmography

Use the [filmography](https://www.nzfilm.co.nz/filmography) for productions connected to New Zealand. Search returns NZ and international productions. Follow the selected slug to read the film page.

```sh
python3 skills/nz-film-catalogue/scripts/cli.py search "Whale Rider" --json
python3 skills/nz-film-catalogue/scripts/cli.py search Love --page 2 --json
python3 skills/nz-film-catalogue/scripts/cli.py show whale-rider
```

- `search` takes an optional keyword. Omit it to browse. A match can come from other fields, so check the title before choosing a result. The genre on a search card can be narrower than the detail page. The production year may be prospective. Search has no published update time.
- Each search returns one page of up to 20 results. Keep the same keyword and follow `next_page` until null. `paging_complete` indicates the last page. `partial` means there are other pages or some records were skipped. Check `skipped` and `warning` on each page for unreadable or duplicate entries. The source total includes skipped entries and can change.
- Pass the exact slug from search to `show`, including macrons. It returns the page's production details, runtime label in minutes if listed, and published credit groups with roles where present. Missing fields are unknown. Do not infer the scope of a series runtime or assume a complete cast list.
- Both accept `--json`. Retrieval time is UTC. Detail `latest_data` is the page modification timestamp with the source offset. The watch tag does not establish current availability, a platform or a release date.

The [NZFC footer](https://www.nzfilm.co.nz/filmography) states New Zealand Film Commission copyright. No open licence or commercial reuse grant was identified. Credit the Commission and link to the production. The site's [robots.txt](https://www.nzfilm.co.nz/robots.txt) disallows automated access to this path for GPTBot and other named crawlers. Check that your use is allowed. See [source notes](references/source-notes.md).

The Commission’s robots.txt excludes GPTBot, Google-Extended and PerplexityBot.
