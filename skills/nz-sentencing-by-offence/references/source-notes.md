# Source notes

- Primary owner: Stats NZ
- Primary source: https://figure.nz/table/H1VoRYQpm4kKVU7S
- Declared outbound hosts: figure.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-30

## How the current edition is found

Each yearly edition gets a new address at Figure.NZ. The CLI reads the table search
(`https://figure.nz/search/?query=convicted&types=t`), whose page carries its results as JSON, and
takes the table with this title and provider and the latest year:

`Crime - Adults convicted in court by offence, gender, age and sentence type 1989–2025`

If the search cannot be read, or the title changes, the last edition checked by hand is used
(`slug` in `scripts/cli.py`) and `meta.warnings` says that it may not be the newest.

## Files

- Full table: 406,818 rows, a CSV of 54,607,198 bytes. That is over the 32 MiB limit of `lib/nzfetch.py`, so it is not read.
- Chart pages: `https://figure.nz/chart/<address>`, about 300 KB each. Each has its figures in a plain HTML table, with
  the year and the offence code in the caption.
- `https://figure.nz/table/H1VoRYQpm4kKVU7S?types=g&page=1` and on lists the charts, 24 to a page: 61 offences and all
  offences by sentence, and 59 offences by age group and gender.
- `references/charts.json` has those addresses, read on 30 December 2026. When the search lists a newer edition the CLI
  reads the list from the site instead, which takes about 35 seconds the first time.

- UTF-8 CSV with a byte order mark. Columns are matched by name; a missing one is exit 6.
- `/table/<id>/download` answers HTTP 503 when requests come within a few seconds of each other,
  and 200 some 20 seconds later (seen repeatedly on 30 December 2026).
- Copies are kept in `$XDG_CACHE_HOME/thecolab-nz-tables/figure.nz` (or `~/.cache/...`). A copy is
  used for 24 hours, and up to 30 days with a warning if a new download fails.

## Meaning

- Checked on 30 December 2026: 34 chart pages were compared with the full table for 2025 and every figure matched. In the full table
  the nine kinds of sentence add up to the published total for every offence.
- All offences together: 50,476 in the full table, of which 212 have the gender `Unknown/Organisation`. The page shows 50,264.
- The table covers the District and High Courts and people aged 18 and over. Until 1 July 2019 adults included 17-year-olds,
  and the age group is still labelled `17-19`.
- Offence groups follow a classification that changed in July 2025 (ANZSOC 2.0).
- Some smaller offence groups in the full table have no chart, and a few have only one of the two kinds.
