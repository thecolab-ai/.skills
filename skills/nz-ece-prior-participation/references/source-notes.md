# Source notes

- Publisher: Ministry of Education, republished by Figure.NZ (the Figure.NZ Trust)
- Primary source: https://figure.nz/table/4LFkoWXxRLJ57djP
- Original page: https://www.educationcounts.govt.nz/statistics/participation
- Dataset checked: Prior Participation in Early Childhood Education June 2026
- Outbound host: figure.nz
- Authentication: none
- Last verified: 2026-12-30

## Addresses

| Table | Page checked last | Released |
|---|---|---|
| Prior participation in ECE by ethnic group and territorial authority Dec 2018-Jun 2026 | https://figure.nz/table/4LFkoWXxRLJ57djP | August 2026 |

`/download-source-dataset` after a table address gives the publisher's original file. That is what this skill reads. The
`/download` address gives Figure.NZ's tidied CSV, but it answered HTTP 503 to about three requests in four when checked.

Figure.NZ lists only the current edition of a table and gives each edition a new address. The skill therefore searches
`https://figure.nz/search/?query=…&types=t` for the table's exact title (the years may differ) and publisher, and uses the
edition with the latest year. If the search fails or the title has changed, it uses the address above and warns that it
could not confirm the edition.

## Terms

- Licence: Creative Commons Attribution 4.0 International, declared in each table page's dataset metadata. Credit
  Ministry of Education and Figure.NZ.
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

| Sheet | Used for |
|---|---|
| PPN4 | `--region`, and New Zealand from its Total rows |
| PPN5 | `--district`, including Auckland local boards |
| PPN2 | `--by equity-band` and `--by gender` |
| PPN3 | `--by equity-group` |

Each row is a participation type (rate, attended, did not attend, unknown, total), an area and an ethnic group, with one column per
rolling 12-month period. The sheets on years and hours attended (PPN8 to PPN10) are not used. The regional sheet also splits by
gender; the skill reads its rows for both genders together.

`n` marks figures withheld for fewer than five new entrants. In some regional rows only the smaller counts are withheld.

When checked, attended, did not attend and unknown added up to the total in every one of more than 40,000 published rows and
periods. About one rate in 27 differs by 0.1 from a fresh division, which fits rounding twice. The skill returns the published rate. Figure.NZ's
CSV answered 503 each time it was tried, so this check used the workbook's own totals.

Since 2024 the source has used daily attendance records (ELI), and school enrolment records where there are none, back to December 2018.
Kōhanga reo and playgroup attendance mostly comes from the enrolment records.
