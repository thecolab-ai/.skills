# Source notes

- Primary owner: Ministry of Education
- Primary source: https://figure.nz/table/S95Ii0XJeDDSNmYm
- Declared outbound hosts: figure.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-30

## How the current edition is found

Each yearly edition gets a new address at Figure.NZ. The CLI reads the table search
(`https://figure.nz/search/?query=school+leavers&types=t`), whose page carries its results as JSON, and
takes the table with this title and provider and the latest year:

`Education - School leavers staying on at school to age 17, by region 2015–2025`

If the search cannot be read, or the title changes, the last edition checked by hand is used
(`slug` in `scripts/cli.py`) and `meta.warnings` says that it may not be the newest.

## Files

One table, 396 rows: 11 leaving years, 18 region labels, a number and a percentage for each.

- UTF-8 CSV with a byte order mark. Columns are matched by name; a missing one is exit 6.
- `/table/<id>/download` answers HTTP 503 when requests come within a few seconds of each other,
  and 200 some 20 seconds later (seen repeatedly on 30 December 2026).
- Copies are kept in `$XDG_CACHE_HOME/thecolab-nz-tables/figure.nz` (or `~/.cache/...`). A copy is
  used for 24 hours, and up to 30 days with a warning if a new download fails.

## Meaning

- Regional counts plus `N/A` add up to the New Zealand count in every year from 2015 to 2025.
- Excluded by the Ministry: returning adult students, exchange and fee-paying international students,
  students who moved to another New Zealand school or to home schooling, and students who died.
- `latest_data` is the last day of the leaving year. The edition checked was released in July 2026.
- Figures come out once a year, about five months after the leaving year ends.
