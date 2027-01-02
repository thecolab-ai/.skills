---
name: nz-book-awards
description: "Search New Zealand Book Awards Trust past winners by award year, title, contributor or prize across the Ockham and earlier adult awards or children’s and young adult awards. Includes historical placings as printed. No shortlists or nominations."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "New Zealand Book Awards Trust"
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
  thecolab.source_url: "https://nzbookawards.nz/new-zealand-book-awards/past-winners"
  thecolab.allowed_domains: "nzbookawards.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ Book Awards past winners

Read the public [adult](https://nzbookawards.nz/new-zealand-book-awards/past-winners)
or [children and young adult](https://nzbookawards.nz/new-zealand-book-awards-for-children-and-young-adults/past-winners)
archive with Python 3.10+ and no key.

```bash
python3 skills/nz-book-awards/scripts/cli.py adult --json
python3 skills/nz-book-awards/scripts/cli.py adult --year 1968
python3 skills/nz-book-awards/scripts/cli.py children --query "A Guide to Rocks" --json
```

With no filters, return the latest award year listed. Search all listed
years with `--query` or narrow to one award year with `--year`. Substrings
match entry, credit line, prize or programme, ignoring case and macrons.

Keep the exact prize and programme with each entry. Older years may have
multiple programmes, ranked placings and awards for reviewers or publications.
A title can receive several prizes. Keep credits intact. The optional
publisher and publication year fields may be blank even when those details
appear in the credit line. Always distinguish award year from publication year.

JSON uses `meta` and `results` from `scripts/provenance.py`. Include the
source, UTC retrieval time, matching and archive totals and award years.
`latest_data` is the newest matching award year. Coverage is limited to
`archive_years`. A missing year does not establish that no prizes were given.

Credit the New Zealand Book Awards Trust. Its [terms page](https://nzbookawards.nz/terms)
says information is coming soon. No permission for commercial use or
republication was identified. Share factual results and link to the archive.
See [source notes](references/source-notes.md).
