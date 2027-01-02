# Source notes

- Primary owner: Stats NZ
- Primary source: https://figure.nz/table/EnyQ08QUJe57D9zc
- Declared outbound hosts: figure.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-30

## How the current edition is found

Each yearly edition gets a new address at Figure.NZ. The CLI reads the table search
(`https://figure.nz/search/?query=births+and+deaths&types=t`), whose page carries its results as JSON, and
takes the table with this title and provider and the latest year:

- `Business - Births and deaths of geographic units by territorial authority and industry 2001–2025`
- `Business - Births and deaths of geographic units by region and industry 2001–2025`

If the search cannot be read, or the title changes, the last edition checked by hand is used
(`slug` in `scripts/cli.py`) and `meta.warnings` says that it may not be the newest.

## Files

- Districts and cities: 120,464 rows, 14.7 MB. 25 years, 67 councils and areas, "Area Outside Territorial Authority" and New Zealand.
- Regions: 33,956 rows, 4.1 MB. 16 regions, Chatham Islands and New Zealand.
- Both have 19 industries (ANZSIC divisions A to S) and a total.

- UTF-8 CSV with a byte order mark. Columns are matched by name; a missing one is exit 6.
- `/table/<id>/download` answers HTTP 503 when requests come within a few seconds of each other,
  and 200 some 20 seconds later (seen repeatedly on 30 December 2026).
- Copies are kept in `$XDG_CACHE_HOME/thecolab-nz-tables/figure.nz` (or `~/.cache/...`). A copy is
  used for 24 hours, and up to 30 days with a warning if a new download fails.

## Meaning

- Original data: Stats NZ Aotearoa Data Explorer, business demography, `BDS_BDS_003`. The edition checked was released on
  30 October 2025. The February 2026 figures were due in late 2026 but were not on Figure.NZ on 30 December 2026.
- A birth is a unit that did not exist in the two years before. A death is a unit that is gone in that year and the
  next. Mergers, takeovers, break-ups and short breaks are left out.
- The register covers economically significant enterprises: generally all employers, and others above $30,000 of GST
  turnover a year. From 2016 the source is the Statistical Business Register; before that the Longitudinal Business Frame.
- The employee count is a head count for February.
