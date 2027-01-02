# Source notes

- Publisher: Ministry of Education, republished by Figure.NZ (the Figure.NZ Trust)
- Primary source: https://figure.nz/table/NhzacdYKNl0k600b
- Original page: https://www.educationcounts.govt.nz/statistics/stand-downs,-suspensions,-exclusions-and-expulsions
- Dataset checked: School Student Engagement and Participation: Time Series stand-downs 2025
- Outbound host: figure.nz
- Authentication: none
- Last verified: 2026-12-30

## Addresses

| Table | Page checked last | Released |
|---|---|---|
| Age-standardised stand-down rates in schools by region 2000-2025 | https://figure.nz/table/NhzacdYKNl0k600b | September 2026 |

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
| 5. Regional Council | `--region`, and New Zealand from its Total row |
| 6a and 6b Territorial Authority | `--district`: rates in 6a, cases in 6b |
| 2, 3, 7, 8, 9 | `--by` ethnicity, gender, reason, equity group and equity band |

The sheets by education area are not used, and nor are the percentages by reason. Rates are standardised to the age-specific
rates of the newest year. Withdrawn and voided stand-downs are excluded.

When checked, 884 regional and national values matched Figure.NZ's CSV, and in every year the regions, districts, genders,
reasons and equity groups each added up to the total cases. Figure.NZ labels `Area Outside Region` as the Chatham Islands.

`Not Applicable` (no area recorded) is blank in most years. The skill reports a blank as no value, not as zero.

The data is flagged as stale 640 days after the newest year ended, because the 2025 figures came out in September 2026.
