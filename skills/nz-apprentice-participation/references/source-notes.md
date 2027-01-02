# Source notes

- Publisher: Ministry of Education, republished by Figure.NZ (the Figure.NZ Trust)
- Primary source: https://figure.nz/table/EtCpz2JJEjiPv47V
- Original page: https://www.educationcounts.govt.nz/statistics/new-zealands-workplace-based-learners
- Dataset checked: Tertiary Education Participation: Participation in workplace-based learning 2025
- Outbound host: figure.nz
- Authentication: none
- Last verified: 2026-12-30

## Addresses

| Table | Page checked last | Released |
|---|---|---|
| Apprentices by region 2016-2025 | https://figure.nz/table/EtCpz2JJEjiPv47V | May 2026 |
| Apprentices by region and field of study 2025 (same workbook) | https://figure.nz/table/je8R5X6MRQh7RR8W | May 2026 |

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
| ITP.13 | `area`: regions, then districts, each with all apprentices on the left and New Zealand Apprentices on the right |
| ITP.15 | `fields`: broad, narrow and detailed fields over time |
| ITP.16 | `fields --region`: the same fields by region, newest year only |

Trainees who are not apprentices, new entrants and figures by training organisation are in other sheets and are not used.
Apprentices here are Modern Apprentices, New Zealand Apprentices, and trainees whose programme meets the same level and credits.

When checked, every value in both Figure.NZ CSVs that the skill also publishes matched the workbook.

## The Auckland gap

In 2025 the regions add up to 54,780 against a national total of 59,720, although someone can count in two regions. The
districts add up to 60,030. Elsewhere, regions and their districts agree closely (Canterbury 7,670 against 7,750), but Auckland is 12,170 as a region and 16,995 as a district. The workbook
does not explain it. The warning is worked out from the live figures, so it stops if the publisher fixes them.

The data is flagged as stale 580 days after the newest year ended, because the 2025 figures came out in May 2026.
