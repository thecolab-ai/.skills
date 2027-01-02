# Source notes

- Primary owner: Ministry of Education
- Primary source: https://figure.nz/table/0zV4Vmt8SrMesuhB
- Declared outbound hosts: figure.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-30

## How the current edition is found

Each yearly edition gets a new address at Figure.NZ. The CLI reads the table search
(`https://figure.nz/search/?query=homeschooling&types=t`), whose page carries its results as JSON, and
takes the table with this title and provider and the latest year:

`Homeschooling - Students by region 1998–2025`

If the search cannot be read, or the title changes, the last edition checked by hand is used
(`slug` in `scripts/cli.py`) and `meta.warnings` says that it may not be the newest.

## Files

One workbook, `/table/<id>/download-source-dataset`, which is the Ministry's own file with all six
breakdowns. The CLI reads that instead of the six CSV tables made from it, because the CSV for districts
prints the old Auckland City as plain "Auckland" (348 in 2025), which reads as the whole city (2,278).

- Sheets are found by name and checked by title. The first column of the district sheet is headed
  "Regional Council" by mistake at the source, so its title is what identifies it.
- Each sheet has one column for each year from 1998 and ends with a Total row.

- `/table/<id>/download` answers HTTP 503 when requests come within a few seconds of each other,
  and 200 some 20 seconds later (seen repeatedly on 30 December 2026).
- Copies are kept in `$XDG_CACHE_HOME/thecolab-nz-tables/figure.nz` (or `~/.cache/...`). A copy is
  used for 24 hours, and up to 30 days with a warning if a new download fails.

## Meaning

- "Unknown" is students with no region or district recorded. They are in the total.
- The Ministry's own page, `educationcounts.govt.nz/statistics/homeschooling`, sends automated requests to a
  browser challenge, so it is not used here. `meta.original_source_page` links to it.
- The edition checked was released in December 2025. Figures come out once a year.
