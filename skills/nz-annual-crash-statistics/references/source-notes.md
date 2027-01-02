# Source notes

- Publisher: Ministry of Transport, republished by Figure.NZ (the Figure.NZ Trust)
- Primary source: https://figure.nz/table/WWP1J23wQ0YjyNX6
- Original page: https://www.transport.govt.nz/statistics-and-insights/safety-annual-statistics/sheet/crash-and-injury-data
- Dataset checked: Annual Crash Statement 2024
- Outbound host: figure.nz
- Authentication: none
- Last verified: 2026-12-30

## Addresses

| Table | Page checked last | Released |
|---|---|---|
| Crashes by road type by time of the week 1990-2024 | https://figure.nz/table/WWP1J23wQ0YjyNX6 | 10 February 2026 |

`/download-source-dataset` after a table address gives the publisher's original file. That is what this skill reads. The
`/download` address gives Figure.NZ's tidied CSV, but it answered HTTP 503 to about three requests in four when checked.

Figure.NZ lists only the current edition of a table and gives each edition a new address. The skill therefore searches
`https://figure.nz/search/?query=…&types=t` for the table's exact title (the years may differ) and publisher, and uses the
edition with the latest year. If the search fails or the title has changed, it uses the address above and warns that it
could not confirm the edition.

## Terms

- Licence: Creative Commons Attribution 4.0 International, declared in each table page's dataset metadata. Credit
  Ministry of Transport and Figure.NZ.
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

## The workbook

Nineteen flat sheets, one heading row each. The first column is the year, then one or two describing columns, then four counts.
Thirteen sheets count crashes: nationally, by `Region` and by `TA` (district), each with road type, holidays or weekends. Six count
people: by transport mode, age group and gender, alone or in pairs.

A combination with no crashes has no row in most sheets. In every sheet, year and holiday checked, the rows present add up
exactly to the national figure, so a missing row means none. The skill repeats that check on each answer and returns no value if it fails.

When checked, all 1,448 values in Figure.NZ's CSV of road type by time of the week matched the workbook.

## Definitions from the source

- Only crashes on public roads that involve a motor vehicle. A cyclist hitting a pedestrian is left out.
- Christmas New Year: begins in December of the year stated. Its length depends on where the statutory days fall.
- Easter: 4 pm Thursday to 6 am Tuesday.
- Sovereign's Birthday and Labour Weekend: 4 pm Friday to 6 am Tuesday.
- Matariki, from 2022: 4 pm Thursday to 6 am Monday.
- The source does not say which hours count as the weekend in the `Weekends Weekdays` sheets.

The data is flagged as stale 800 days after the newest year ended, because the 2024 figures came out in February 2026.
