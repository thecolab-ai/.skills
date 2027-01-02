---
name: nz-art-exhibitions
description: "Find New Zealand gallery exhibitions by region, artist or title in the Art News Aotearoa directory and check individual venue and date labels. No ticketing or opening hours."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Art News New Zealand Limited"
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
  thecolab.source_url: "https://artnews.co.nz/exhibitions/"
  thecolab.allowed_domains: "artnews.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Art News Aotearoa exhibitions

Search the [Art News directory](https://artnews.co.nz/exhibitions/). The
first page had 100 cards at verification, including overseas exhibitions
and past dates. Always say the directory is partial.
Report `skipped_count`, `skipped_positions` and names in `skipped` when cards cannot be verified.
Positions start at 1 on the unfiltered page. `total_on_page` includes those
cards. A search can miss a skipped listing.

```sh
python3 skills/nz-art-exhibitions/scripts/cli.py --json
python3 skills/nz-art-exhibitions/scripts/cli.py --region lower-south-island --query cerulean --json
python3 skills/nz-art-exhibitions/scripts/cli.py --show cerulean-astor-bristed
```

- Use a code from `available_regions` or its directory label, such as
  `Auckland & Northland`. Combine with a substring of
  the heading (often artist or show and gallery), ignoring case and macrons.
- For dates, pass a current result's exact slug to `--show`. Examples age
  out of the index. Quote the venue lines and date range as given in venue
  local dates (NZST/NZDT in mainland New Zealand). Never infer a missing
  year, city, holiday opening or current availability.
- `exhibition_title` is the emphasised show name where identified. Keep
  “ONGOING” as printed. For an undated online footer, `dates` is null.
  Say the footer gives no dates.
- Include the listing URL, index source and UTC retrieval time. The index's
  `latest_data` and article's `modified` describe page edits only.
- An absent card in a fully parsed index returns code 2. Unrecognised footers, including some
  nonstandard dates or online events, return 6. Refer to the listing link.

[Terms](https://artnews.co.nz/terms-conditions/) reserve copyright. Permission
is required for reproduction, republication, distribution or commercial
exploitation except as permitted by law. Limit output to factual lookups
and links. See [source notes](references/source-notes.md).

A failed search with skipped cards exits 6 because a match may be unreadable. A missing grid cannot establish an empty index.
