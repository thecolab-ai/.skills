---
name: au-marine-notices
description: "Search Australia’s AMSA marine notice index by number, title or category. Distinguishes current and recently cancelled listings with original HTML and PDF links where published. Excludes local navigation warnings, advice and legal conclusions."
license: MIT
compatibility: "Requires Python 3.10+, Australia/Sydney timezone data and network access"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "transport"
  thecolab.source_owner: "Australian Maritime Safety Authority"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.amsa.gov.au/about/regulations-and-standards/index-marine-notices"
  thecolab.allowed_domains: "www.amsa.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian marine notice index

Search the [AMSA index](https://www.amsa.gov.au/about/regulations-and-standards/index-marine-notices)
from this skill folder. It covers national marine notices. For local hazards
or waterway restrictions use the relevant local authority.

```bash
python3 scripts/cli.py --listing current --search cruise
python3 scripts/cli.py --number 2025/01 --json
```

By default both tables are returned. Use `--listing current` or
`--listing recently-cancelled` to select one table. Both `--number` and
`--search` accept a notice number such as 2026/03 or 2026/3. Use `--search`
for a title or category substring too. Matching ignores case, accents,
quotes and dash style. Filters combine.

- Always give `listing`, number, title and the index URL and date
  (`meta.latest_data`). Include UTC retrieval time and `returned` of
  `total_notices`. The update date belongs to the index. Individual
  publication and cancellation dates are unknown.
- For current listings include the category and published HTML and PDF
  links. The recently cancelled table supplies only number and title.
  Null fields are unknown. It is not a full historical register.
- When `meta.partial` is true, report `incomplete_count` and the affected
  current notice numbers and fields in `meta.incomplete`. These rows are
  retained. A search can miss matches in blank categories.
  Report `skipped_count` and `skipped` for unreadable rows, years after
  the index date and repeated numbers. Identical listings appear once.
  Conflicting entries for a number are all withheld, even across tables.
  Skipped rows count toward source totals but are omitted from results.
  Row numbers start at one within each listing, excluding the header.
- Preserve the warning. Current means listed under that heading when
  retrieved. Do not infer safety, legal obligations or a vessel's route.
  A failed search leaves the notice's status unknown.

Credit **© Australian Maritime Safety Authority 2020** and note any filtering
and formatting. [AMSA copyright](https://www.amsa.gov.au/copyright) specifies
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) unless otherwise
specified, excluding the Commonwealth Coat of Arms, agency logo and third-party
content.

See [source notes](references/source-notes.md) for parsing and error handling.
Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for one live
page. JSON uses `scripts/provenance.py`.

AMSA robots.txt excludes /search/ and requests at least 10 seconds between requests, including across runs.

A blank table exits 6 even when the other table has notices. An inconclusive miss due to skipped rows or missing search categories exits 6.
