# Source notes

- Primary owner: Department of Internal Affairs
- Primary source: https://figure.nz/table/sDPYkBevnoh0ZIrF
- Declared outbound hosts: figure.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-30

## How the current edition is found

Each yearly edition gets a new address at Figure.NZ. The CLI reads the table search
(`https://figure.nz/search/?query=gambling&types=t`), whose page carries its results as JSON, and
takes the table with this title and provider and the latest year:

`Gambling - Gambling operators financial statistics by type (Actual) 2011–2025`

If the search cannot be read, or the title changes, the last edition checked by hand is used
(`slug` in `scripts/cli.py`) and `meta.warnings` says that it may not be the newest.

## Files

One table, 165 rows: 15 financial years, four types and a total, up to three measures each.

- UTF-8 CSV with a byte order mark. Columns are matched by name; a missing one is exit 6.
- `/table/<id>/download` answers HTTP 503 when requests come within a few seconds of each other,
  and 200 some 20 seconds later (seen repeatedly on 30 December 2026).
- Copies are kept in `$XDG_CACHE_HOME/thecolab-nz-tables/figure.nz` (or `~/.cache/...`). A copy is
  used for 24 hours, and up to 30 days with a warning if a new download fails.

## Meaning

- The Department compiles the figures from the Electronic Monitoring System and the operators.
- Its own dataset is on data.govt.nz ("Gambling Expenditure Statistics"); `meta.original_source_page` links to it.
- The financial year is each operator's balance date: 30 June for most, 31 July for the TAB's
  predecessor and 31 March for Dunedin Casino. `latest_data` uses 30 June.
- The edition checked was released on 1 March 2026.
