# Source notes

- Primary owner: Department of Internal Affairs
- Primary source: https://catalogue.data.govt.nz/dataset/baby-name-popularity-over-time
- Data licence: CC BY 4.0
- Declared outbound hosts: catalogue.data.govt.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

Read the catalogue page’s embedded JSON-LD to find the CSV, expected byte
length, attribution and coverage. Respect the ten-second delay in
[robots.txt](https://catalogue.data.govt.nz/robots.txt). The lookup uses
the public dataset page and its download. No catalogue API calls.

Check both sex groups for every year since 1900. Warn when the annual series is over 366 days past its last year end.

In December 2026 the CSV contained question marks and invalid UTF-8 bytes
in some names. The catalogue warns of symbol loss. Skip those records
without guessing their intended spelling. Identify them by CSV record
number counting the header as 1, registration year and sex. Keep valid
capitalisation variants separate. This series differs from the separate
Māori names release, which groups variants and uses other periods.

Fixtures contain selected fields of the [DIA dataset](https://catalogue.data.govt.nz/dataset/baby-name-popularity-over-time)
and aggregate counts from 2023 to 2025, reformatted under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The catalogue
size is adjusted for the subset. Tests supply synthetic earlier rows.

The catalogue robots.txt excludes /api/ from crawling.

An empty or header-only CSV exits 6, even if the catalogue size matches.
