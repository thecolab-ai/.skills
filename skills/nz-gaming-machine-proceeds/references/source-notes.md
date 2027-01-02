# Source notes

- Publisher: Department of Internal Affairs, republished by Figure.NZ (the Figure.NZ Trust)
- Primary source: https://figure.nz/table/CEjIc6u8kRue3lQY
- Original page: https://catalogue.data.govt.nz/dataset/gaming-machine-profits-gmp-dashboard
- Dataset checked: GMP Quarterly Dashboard March 2026
- Outbound host: figure.nz
- Authentication: none
- Last verified: 2026-12-30

## Addresses

| Table | Page checked last | Released |
|---|---|---|
| Gaming machines, venues and total gaming machine proceeds by territorial authority Q1 2015-Q1 2026 | https://figure.nz/table/CEjIc6u8kRue3lQY | 3 June 2026 |
| The same by Auckland local board (same source file) | https://figure.nz/table/UnuOKtM8nED19Qfk | 3 June 2026 |

`/download-source-dataset` after a table address gives the publisher's original file. That is what this skill reads. The
`/download` address gives Figure.NZ's tidied CSV, but it answered HTTP 503 to about three requests in four when checked.

Figure.NZ lists only the current edition of a table and gives each edition a new address. The skill therefore searches
`https://figure.nz/search/?query=…&types=t` for the table's exact title (the years may differ) and publisher, and uses the
edition with the latest year. If the search fails or the title has changed, it uses the address above and warns that it
could not confirm the edition.

## Terms

- Licence: Creative Commons Attribution 4.0 International, declared in each table page's dataset metadata. Credit
  Department of Internal Affairs and Figure.NZ.
- Figure.NZ terms: https://figure.nz/get-involved/our-terms. Original providers must be cited, and the site is to be used
  only for "providing data about New Zealand in an accessible format". Nothing there bars automated access.
- https://figure.nz/robots.txt asks for five seconds between requests. The skill waits that long, also between commands.

## Requests, cache and errors

A first command makes two requests per table: the search and the file. Both are kept for 24 hours in
`$XDG_CACHE_HOME/thecolab-skills/figure-nz` (or `~/.cache/...`) with their original retrieval time, and only once the file has
been read without error. A passing 503 is tried three times.

| Exit | Meaning |
|---:|---|
| 2 | Unknown name, year or option. The message lists what fits. |
| 4 | figure.nz refused or challenged the request |
| 5 | figure.nz did not answer, or answered with a server error |
| 6 | The file is missing or its layout changed. Do not answer from memory. |

## The file

A CSV with one line per district, quarter and measure: `Quarter, Year, Territorial Authority, Territorial Authority - Final, Region,
Category, Value, Units`.

- `1/03/2026 0:00` means the quarter that ended on 31 March 2026.
- The skill reads the categories `GMP` (proceeds), `Venues` and `EGMs` (machines). It leaves out the inflation-adjusted proceeds,
  their index, and venue counts by deprivation band.
- `Territorial Authority` splits Auckland into local boards. `Territorial Authority - Final` says when a district includes another,
  for example "Hurunui District (June 2019 quarter onwards includes Kaikoura District)". The skill turns that into the `note`.
- Names are the source's own, so Whanganui appears as "Wanganui District" and Tauranga as "Tauranga District". The usual names work too.

When checked, all 8,685 proceeds, venue and machine figures in the Figure.NZ CSV matched the source file, and no district had a zero for proceeds.

The department's catalogue page, https://catalogue.data.govt.nz/dataset/gaming-machine-profits-gmp-dashboard, answered this skill's
builder with a browser check, so the skill does not use it.

Every answer links to https://www.dia.govt.nz/gambling-statistics-gmp-dashboard, the department's page of newer national figures. The
skill only gives that link and never fetches `www.dia.govt.nz`.

The data is flagged as stale 200 days after the newest quarter ended. The March 2026 quarter reached Figure.NZ on 3 June 2026.
