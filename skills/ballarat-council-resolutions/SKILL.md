---
name: ballarat-council-resolutions
description: "Search City of Ballarat council resolutions in Victoria, Australia by keyword, meeting date or resolution number. Returns topics, recorded wording, movers, seconders and responsible officers from the historical register. Excludes agendas, live meetings and implementation status."
license: MIT
compatibility: "Requires Python 3.10+, Australia/Melbourne zone data and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "vic"
  thecolab.place: "ballarat"
  thecolab.category: "government"
  thecolab.source_owner: "City of Ballarat"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://data.ballarat.vic.gov.au/explore/dataset/council-resolutions/"
  thecolab.allowed_domains: "data.ballarat.vic.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Ballarat Council Resolutions

Search [City of Ballarat Council Resolutions](https://data.ballarat.vic.gov.au/explore/dataset/council-resolutions/)
from this directory. This is a historical register. It can lag published
minutes. Always give the latest listed meeting and register modification time.

```bash
python3 scripts/cli.py --meeting 2026-10-14
python3 scripts/cli.py --number R107/16 --json
python3 scripts/cli.py --search 'Eureka Street Road Safety' --json
```

- Choose one filter. Meeting dates are local calendar dates in
  Australia/Melbourne. Search ignores case, accents, apostrophes and dash style in
  the topic or resolution text, ignoring line breaks and extra spaces.
  Keep the printed number's punctuation. A trailing LOST label can be on the
  same line, on a separate line or omitted. If a number like R53/16 has
  no direct match, the CLI accepts a single padded label such as R053/16
  and flags this in `meta.note`. Preserve the source's leading zeros.
- Quote the meeting date, topic, full resolution number including any
  LOST label and recorded wording. A motion appearing here does not
  establish that it passed, was implemented or remains current. Preserve
  separate entries with the same number. Never infer missing details.
- `moved`, `seconded` and `responsible_officer` give the council's recorded
  names or roles where available. A null means unknown. These fields do
  not establish how anyone voted. Report nonempty `role_issue_positions`
  for rows retained with absent or malformed role fields.
- Return the source URL and UTC retrieval time. State how many rows
  matched and how many were returned. The default is 20 newest matches,
  undated rows last. Increase `--limit` if `truncated` is true.
- Report `partial`, register-wide `incomplete_records` (missing a meeting
  date, number, topic or resolution text, retained with nulls)
  and `skipped_count` with `skipped_positions` (one-based export positions).
  No match applies only to searchable records in this snapshot.

Credit City of Ballarat, Council Resolutions,
[CC BY 3.0 Australia](https://creativecommons.org/licenses/by/3.0/au/).
Fields are selected, filtered and sorted. [robots.txt](https://data.ballarat.vic.gov.au/robots.txt)
disallows automated access to this path (`/api/`). Check that your use is allowed.
See [source notes](references/source-notes.md) for coverage and errors.

A zero register count and empty export together exit 0. No match in a populated file exits 2, or 6 if skipped rows could match.
