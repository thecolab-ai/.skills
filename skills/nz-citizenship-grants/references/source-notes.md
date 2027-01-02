# Source notes

- Publisher: Department of Internal Affairs, republished by Figure.NZ (the Figure.NZ Trust)
- Primary source: https://figure.nz/table/tynV0S5RiKdKWke8
- Original page: https://catalogue.data.govt.nz/dataset/country-of-birth-for-people-granted-new-zealand-citizenship
- Dataset checked: Citizenship Statistics: New citizens by grant by country of birth 2025
- Outbound host: figure.nz
- Authentication: none
- Last verified: 2026-12-30

## Addresses

| Table | Page checked last | Released |
|---|---|---|
| Granted citizenship by country 1949-2025 | https://figure.nz/table/tynV0S5RiKdKWke8 | 13 January 2026 |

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

## The workbook

One sheet, `Data`: years across the top, a row type in column A and a country in column B. `Original data` rows are the names
as recorded (333 and Total). `Aggregated data` rows are 49 totals Figure.NZ worked out for countries recorded under more than one
name. It does not list which names went into each.

`.` is treated as none: Figure.NZ's CSV shows those cells as 0, and in every year from 1949 to 2025 the countries add up to
the published Total only when they count as nothing. When checked, every value from 2016 to 2025 matched Figure.NZ's CSV.

The search also finds a cumulative table with a similar title. The skill ignores it.

The data is flagged as stale 430 days after the newest year ended.
