---
name: hamilton-found-dogs
description: "Search Hamilton City Council's New Zealand found dog register by breed, colour, sex, suburb or date found. Published kennel entries only. No individual identification, current custody, claims or adoption."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "community"
  thecolab.source_owner: "Hamilton City Council"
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
  thecolab.source_url: "https://hamilton.govt.nz/dogs-and-other-animals/dogs/lost-and-found-dogs"
  thecolab.allowed_domains: "hamilton.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Hamilton found dogs

Read one [Hamilton City Council register](https://hamilton.govt.nz/dogs-and-other-animals/dogs/lost-and-found-dogs).
Run from this skill directory. Allow at least five seconds between
requests under the [site crawl delay](https://hamilton.govt.nz/robots.txt).

```bash
python3 scripts/cli.py --location Frankton
python3 scripts/cli.py --breed Terrier --colour Black --json
```

Omit filters for the full single-page table. Combine breed, colour and
location substrings (case and macron insensitive), exact `--gender`
(male or female) and `--found` (YYYY-MM-DD, Pacific/Auckland).
Searches reflect the council's wording. No match leaves custody unknown.

- Return the full description, date and location with the page URL and UTC
  retrieval time. Missing values are unknown. The latest data date is
  the newest find in the table. The council gives no refresh time.
- Counts refer to entries. Identical rows can occur, with no public
  identifiers to tell them apart. Row positions can change.
- Entries may be old. Never infer identification, absence from the
  shelter, current custody, claim deadlines or adoption availability.
  No reports, claims, payments or contact with the council.

Credit © Hamilton City Council. The [terms of use](https://hamilton.govt.nz/terms-of-use)
allow personal, informational and non-commercial use only, with source
and copyright acknowledged. The site disallows AI training. The MIT
licence covers code. See [source notes](references/source-notes.md).
