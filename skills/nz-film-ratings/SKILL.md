---
name: nz-film-ratings
description: "Search New Zealand Classification Office film and game ratings by title. Use for age labels, content warnings, approved formats and issue dates by version. Excludes featured reviews and suitability advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Classification Office"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.classificationoffice.govt.nz/find-a-rating/"
  thecolab.allowed_domains: "www.classificationoffice.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ film ratings

Run from the skill folder with Python 3.10+ and public internet access.

```bash
python3 scripts/cli.py search "Whale Rider"
python3 scripts/cli.py search Deadpool --json
python3 scripts/cli.py search Shrek --page 2 --json
```

Search returns one page of up to 20 numbered matches from
[Find a rating](https://www.classificationoffice.govt.nz/find-a-rating/).
The site may match related titles. Match the title, production, alternate title,
running time and approved formats before quoting the label, wording and content
note together. Keep films, games and different editions separate. Preserve numeric
labels exactly. Never add an R prefix or infer a label from a content note.
A blank field means the listing does not show it. A missing match leaves the rating
unknown. Featured reviews are outside this search.

Start at page 1 and follow `meta.next_page` until null for all matches.
`meta.total` counts listings, including multiple editions. `complete` means the
response alone contains every match. `issued_on` is the NZ calendar date of the
label or null when blank. A blank Approved formats entry stays empty.
No catalogue refresh date is published.
Running time includes the source units. Retrieval time is UTC.

`scripts/provenance.py` supplies JSON metadata and errors. Exit 2 means invalid
input or no numbered matches, 4 blocked or rate limited, 5 unavailable and 6
an unexpected page. Run `scripts/test_contract.py` offline and
`scripts/smoke_test.py` for one live check.

The [Classification Office](https://www.classificationoffice.govt.nz/) claims
copyright in the footer. No open reuse licence or commercial permission was
identified on the results or [privacy page](https://www.classificationoffice.govt.nz/privacy-and-transparency/).
Check permission before republishing. robots.txt returned HTTP 403 at verification.

See [source notes](references/source-notes.md) for paging and fixture details.
