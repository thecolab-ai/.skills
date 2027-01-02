---
name: nz-ece-prior-participation
description: "Look up what share of New Zealand children starting school had regularly attended early childhood education (ECE) in the six months before, from the Ministry of Education. Gives the published rate and the numbers who did, did not or are unknown, for the country, a region, a district or an Auckland local board, by ethnicity, and nationally by gender and school equity index. Use for how many new entrants in Hamilton went to preschool, kindergarten or kōhanga reo. Not for finding a centre, current ECE enrolments, fees, vacancies, hours or licensing."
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
  thecolab.source_url: "https://figure.nz/table/4LFkoWXxRLJ57djP"
  thecolab.allowed_domains: "figure.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Early childhood education before starting school

The share of children starting school who had regularly attended early childhood education (ECE), read with `scripts/cli.py`.

```bash
python3 scripts/cli.py area
python3 scripts/cli.py area --district Hamilton --year 2019-2026
python3 scripts/cli.py area --region Northland --ethnicity all
python3 scripts/cli.py area --district all --limit 100
python3 scripts/cli.py area --year 2025 --quarter dec
python3 scripts/cli.py breakdown --by equity-band
python3 scripts/cli.py breakdown --by gender --ethnicity Māori --json
```

- `--year`: `latest` (default), `all`, `2024` or `2019-2026`.
- `--quarter`: the month each 12-month period ends: `mar`, `jun`, `sep`, `dec` or `all`. By default it is the newest period's month,
  so years don't overlap. Periods go back to December 2018.
- `--ethnicity`: one group or `all`. Without it, everyone is counted together.
- `--district` also takes an Auckland local board. `--district Auckland` gives all of Auckland.
- Every command takes `--json`.

## Reading the answer

- It covers **children who started school** in the 12 months to `year_ended`, not children in ECE now.
- `attended` means regularly, in the six months before starting school.
- **The rate leaves out unknowns**: attended as a share of attended plus did not attend. Quote the published `rate_percent`. It can
  differ by 0.1 from your own division because of the source's rounding.
- **Withheld figures are not zero.** The source hides groups of fewer than five children. In a few old rows only one
  count is hidden and the others already add up to the total; the note then says it is none.
- Small areas swing a lot. The Chatham Islands rate rests on nine children.
- A child counts in every ethnic group they belong to, so ethnic groups add to more than the total.
- The area is where the school is. Correspondence and home-schooled children are only in the national total, so areas add to less.
- The Ministry updates this every quarter, and Figure.NZ may lag. After 240 days the answer is marked `STALE`: pass it on.

## Source and terms

Ministry of Education data, republished by Figure.NZ under CC BY 4.0. Credit both. Each answer gives the table link, edition,
release date and retrieval time. The first command takes about 10 seconds because figure.nz asks for a pause between requests.

`references/source-notes.md` covers addresses, terms, the cache and error codes. Run `scripts/test_contract.py` for the
offline checks and `scripts/smoke_test.py` for a live one.
