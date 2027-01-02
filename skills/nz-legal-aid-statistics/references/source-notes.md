# Source notes

- Publisher: Ministry of Justice, republished by Figure.NZ (the Figure.NZ Trust)
- Primary source: https://figure.nz/table/ExQyzzwnd1vXSSio
- Original page: https://www.justice.govt.nz/justice-sector-policy/research-data/justice-statistics/data-tables/
- Dataset checked: Justice Statistics: Legal aid grants 2025
- Outbound host: figure.nz
- Authentication: none
- Last verified: 2026-12-30

## Addresses

| Table | Page checked last | Released |
|---|---|---|
| Legal aid grants, by region | https://figure.nz/table/ExQyzzwnd1vXSSio | 16 September 2025 |
| Legal aid grants expenditure, by type | https://figure.nz/table/w87oS0uSxU3s3oJC | 16 September 2025 |

`/download-source-dataset` after a table address gives the publisher's original file. That is what this skill reads. The
`/download` address gives Figure.NZ's tidied CSV, but it answered HTTP 503 to about three requests in four when checked.

Figure.NZ lists only the current edition of a table and gives each edition a new address. The skill therefore searches
`https://figure.nz/search/?query=…&types=t` for the table's exact title (the years may differ) and publisher, and uses the
edition with the latest year. If the search fails or the title has changed, it uses the address above and warns that it
could not confirm the edition.

## Terms

- Licence: Creative Commons Attribution 4.0 International, declared in each table page's dataset metadata. Credit
  Ministry of Justice and Figure.NZ.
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

Both tables come from the same workbook. Each sheet stacks several tables, and each table starts with a title such as `Table 2a: …`.

| Sheet | Tables used |
|---|---|
| 1.Total grants and expenditure | 1a grants and 1b expenditure (NZ dollars), by type |
| 2.Grants by region | 2a criminal, 2b family, 2c civil, 2d Waitangi Tribunal |
| 3.Grants by applicant gender | 3a to 3d, same types |
| 4.Grants by applicant age | 4a to 4d, same types |

The percentage and yearly-change columns are ignored. `-` means no information exists, and 0 is a real zero.

When checked, all 730 values in Figure.NZ's two CSVs matched the workbook, and each breakdown added up to its Total in every year.
Figure.NZ writes `Unknown` where the workbook has `No Region`.

The data is flagged as stale 460 days after the newest June year ended, because the last edition came out in mid-September.
