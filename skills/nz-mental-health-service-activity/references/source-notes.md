# Source notes

- Primary owner: Health New Zealand
- Primary source: https://figure.nz/table/fjhmwpPZFx1fkAp5
- Declared outbound hosts: figure.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-30

## How the current edition is found

Each yearly edition gets a new address at Figure.NZ. The CLI reads the table search
(`https://figure.nz/search/?query=mental+health&types=t`), whose page carries its results as JSON, and
takes the table with this title and provider and the latest year:

`Mental Health - People seen by mental health and addiction services by service provider and team type 2013–2025`

If the search cannot be read, or the title changes, the last edition checked by hand is used
(`slug` in `scripts/cli.py`) and `meta.warnings` says that it may not be the newest.

## Files

One table, 2,650 rows: 13 years, five measures, 13 team types and three provider labels, each with a total.

- UTF-8 CSV with a byte order mark. Columns are matched by name; a missing one is exit 6.
- `/table/<id>/download` answers HTTP 503 when requests come within a few seconds of each other,
  and 200 some 20 seconds later (seen repeatedly on 30 December 2026).
- Copies are kept in `$XDG_CACHE_HOME/thecolab-nz-tables/figure.nz` (or `~/.cache/...`). A copy is
  used for 24 hours, and up to 30 days with a warning if a new download fails.

## Meaning

- Source: the PRIMHD collection, through Health New Zealand's mental health and addiction web tool. That tool's
  own host disallows crawlers in `robots.txt`, so this skill reads the Figure.NZ copy.
- The edition checked was released on 7 May 2026, about ten months after the year ended.
- Age, ethnicity, gender, setting and activity are printed as totals only in this table.
- "District health board" is the source's label for all years. The boards ended on 1 July 2022 and their
  services are now part of Health New Zealand.
