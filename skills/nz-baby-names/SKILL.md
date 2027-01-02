---
name: nz-baby-names
description: "Look up New Zealand baby first names and birth registration counts by year and registered sex since 1900. Only published DIA counts of ten or more. No individual records or exact birth dates."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "government"
  thecolab.source_owner: "Department of Internal Affairs"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://catalogue.data.govt.nz/dataset/baby-name-popularity-over-time"
  thecolab.allowed_domains: "catalogue.data.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# New Zealand baby names

Use the [Department of Internal Affairs annual data](https://catalogue.data.govt.nz/dataset/baby-name-popularity-over-time)
for published counts by **year of birth registration**. A child may have
been born in an earlier year. This site refuses most cloud servers.
Run it from a home connection. Allow ten seconds between requests.

From this directory, list the latest year, look up a first name across
years or select one registration year and sex.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --name "Te Ariki" --json
python3 scripts/cli.py --year 2023 --sex F --name Mackenzie --json
```

- Omit `--name` for all readable names in one year. Without `--year`, a
  name lookup covers all available years. Use `--sex F` or `--sex M` to
  limit either query to one registered sex.
- Names match the whole first name ignoring case, accents, quotes and dash spacing. Preserve separate counts for all matching spellings. Rows are ordered by
  newest year, then highest count. The CSV supplies no ranks.
- Only counts of at least ten are published. Absence means unknown. Do
  not infer zero or sum the file to estimate total births. Other sex values
  and registrations without a registration date are excluded. Automated
  splitting of first and middle names can affect results.
- Quote the registration year for each row and report `partial`, any
  `warning` and `skipped_count`. This single CSV has no paging. `total`
  and `skipped` cover the entire file before filters, including unreadable
  names in other years. `returned` counts matching rows. Exit 2 includes
  no match in a populated file without skipped rows. An unverified miss with skipped rows exits 6. A name with accents or macrons may be missing because
  of source encoding. See [source notes](references/source-notes.md).
- `latest_data` is the end of the last New Zealand calendar year in the
  file. Retrieval is UTC.

Credit the Department of Internal Affairs. [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
allows reuse with attribution. Counts have been filtered and reformatted.

The NZ catalogue robots.txt excludes /api/ from crawling and asks for 10 seconds between requests, including separate runs.

An empty or header-only CSV exits 6, even if the catalogue size matches.
