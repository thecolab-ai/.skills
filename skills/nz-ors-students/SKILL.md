---
name: nz-ors-students
description: "Count New Zealand school students funded through the Ongoing Resourcing Scheme (ORS), the Ministry of Education's support for the highest learning-support needs, by district, Auckland local board or region, and by high or very high need. Also national counts by age, gender and ethnicity, yearly since 2005. Use for how many ORS students are in my district and how that changed. Not for whether a child qualifies, how to apply, individual schools, funding amounts, or other learning support."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "education"
  thecolab.source_owner: "Ministry of Education"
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
  thecolab.source_url: "https://figure.nz/table/DSyZb3quJZjETB3H"
  thecolab.allowed_domains: "figure.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ORS students in New Zealand

Counts of students in the Ongoing Resourcing Scheme on 1 July each year, 2005 to 2025, read with `scripts/cli.py`.

```bash
python3 scripts/cli.py students --district "Far North"
python3 scripts/cli.py students --region Waikato --need total --year 2015-2025
python3 scripts/cli.py students --district all --need very-high
python3 scripts/cli.py students
python3 scripts/cli.py breakdown --by ethnicity --need total
python3 scripts/cli.py breakdown --by age --group "Age 10" --year all --json
python3 scripts/cli.py places
```

- `students` gives New Zealand unless you name a `--district` (district, city or Auckland local board) or a `--region`. Either takes `all`.
- `breakdown` is national only: `--by age`, `gender` or `ethnicity`.
- `--need`: `high`, `very-high`, `extension` or `total`. `--year`: `latest` (default), `all`, `2019` or `2015-2025`.
- Every command takes `--json`.

## Reading the answer

- **Give the year.** The newest count Figure.NZ holds is 1 July 2025, released in November 2025. A `STALE` warning means a newer count was due: pass it on.
- **Total** already includes every level of need. Don't add it to the others.
- **Extension** was a one-off group added in 2010. It has no figures in recent years, which is not a zero.
- The source never prints a zero. When a blank level of need means none, the note says so.
- A `DOUBTFUL` warning means a place's levels don't add up to its Total, as with a stray Extension figure for Whau in 2025. Pass it on.
- These are students receiving ORS, not everyone with a disability or learning-support need, and not demand or unmet need.
- `Auckland Region` appears in the district list as the total of the Auckland local boards.
- Published names are kept, such as `Wanganui District`. An unclear name returns an error listing the matches.
- Whether a child qualifies is a Ministry decision. Point people to the Ministry of Education.

## Source and terms

Ministry of Education data, republished by Figure.NZ under CC BY 4.0. Credit both. Each answer gives the table link, edition,
release month and retrieval time. The first command takes about 8 seconds because figure.nz asks for a pause between requests.

`references/source-notes.md` covers addresses, terms, the cache and error codes. Run `scripts/test_contract.py` for the
offline checks and `scripts/smoke_test.py` for a live one.
