# Source notes

- Publisher: Ministry of Education, republished by Figure.NZ (the Figure.NZ Trust)
- Primary source: https://figure.nz/table/d2qpxVX8krxtbmvn
- Original page: https://www.educationcounts.govt.nz/statistics/achievement-and-attainment
- Dataset checked: Tertiary Education Retention & Achievement: Students gaining qualifications from tertiary education providers 2025
- Outbound host: figure.nz
- Authentication: none
- Last verified: 2026-12-30

## Addresses

| Table | Page checked last | Released |
|---|---|---|
| Domestic and international students completing qualifications by sub-sector, provider and qualification 2025 | https://figure.nz/table/d2qpxVX8krxtbmvn | July 2026 |
| Completions by field, level, sub-sector and gender 2025 (same workbook) | https://figure.nz/table/ELe6V1DRf3QFEIfa | July 2026 |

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
| COM.20 | `providers`: provider, year and level, from 2016 |
| COM.21 | `providers --origin`: the same split into domestic and international, newest year only |
| COM.25 | `fields`: provider, broad field and level, newest year only |
| COM.19 | The other names the source uses for a provider |

The other sheets split completions by ethnic group, age and gender, and are not used.

Included: private training establishments that received certain public funding or had students with loans or allowances. Not included:
micro-credentials, formal training schemes and on-job industry training. International students are those studying here without New Zealand or Australian
citizenship or permanent residence.

## Checks made

- The three provider sheets agree with each other for 2025, and with sheets COM.9 (600 values) and COM.13 (780 values).
- Figure.NZ's CSV for `d2qpxVX8krxtbmvn` answered 503 every time, so it was not compared.
- Figure.NZ's CSV for `ELe6V1DRf3QFEIfa` matches the workbook's totals by level (44 values) for universities, polytechnics, private
  establishments and the country. **Its "Wānanga" rows are wrong**: they hold the
  workbook's figures for all public providers (95,915 domestic students, where the workbook has 20,700 for wānanga). The skill reads the workbook, so it is
  not affected.

`also_named` appears only when the domestic, international and total counts in COM.19 all equal those of one provider in COM.21.

The data is flagged as stale 640 days after the newest year ended, because the 2025 figures came out in July 2026.
