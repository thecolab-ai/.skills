---
name: nz-film-festival
description: "Search the New Zealand International Film Festival (NZIFF) archive by title. Read festival year, film year, director, runtime, origin and language labels for standalone listings. Incomplete archive, no live screenings or tickets."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "New Zealand Film Festival Trust"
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
  thecolab.source_url: "https://www.nziff.co.nz/archives/"
  thecolab.allowed_domains: "www.nziff.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZIFF archive search

Use the [New Zealand International Film Festival archive](https://www.nziff.co.nz/archives/)
for historical listings. The Trust describes it as a work in progress.

```sh
python3 skills/nz-film-festival/scripts/cli.py search Lomu --json
python3 skills/nz-film-festival/scripts/cli.py search Love --json
python3 skills/nz-film-festival/scripts/cli.py show 2026/archive/lomu
python3 skills/nz-film-festival/scripts/cli.py show 2017/archive-1/kiki-love-to-love
```

- Search with title keywords. Results can include related films, events
  and collections. If the literal search returns zero cards, the CLI tries
  once more when replacing dashes with spaces and straightening curly quotes
  changes the query. In that case `meta.literal_url` records the first request
  and `meta.source_url` the second. `title_match` indicates that the title or alternate
  title contains the phrase, ignoring case, accents, quotes, dashes and
  commas. Keep related results distinct. The index is undated.
  At 100 results assume a possible cap, report partial coverage and narrow
  the search. No next page observed. A smaller total counts source cards
  including any skipped cards. Check `meta.skipped` and `meta.warning`.
  Missing matches cannot rule out past festival appearances.
- For a standalone film use its returned `key`. Report the programme
  with its year. Autumn Events and shorts return a null key. Follow the
  link for these and for programmes lacking individual credits.
  Keep festival year separate from film year as printed beside the title.
  Report the director credit, runtime in minutes, origin and language
  label including any subtitle qualifications. Detail pages may also list
  an alternate title and credit labels. Preserve grouped names and roles
  as printed. Missing data is unknown.
- Both commands accept `--json`. Include source links, page modification
  date where given and UTC retrieval time. No current session, ticket,
  age-rating or streaming availability claims.

© New Zealand Film Festival Trust. [Terms and privacy](https://www.nziff.co.nz/about/privacy-policy-terms-and-conditions/)
cover personal information, prizes and refunds. Information is current at
publication. No open licence found. Return factual metadata and links.
See [source notes](references/source-notes.md).
