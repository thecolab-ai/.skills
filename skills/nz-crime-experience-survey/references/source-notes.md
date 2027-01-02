# Source notes

- Primary owner: Stats NZ
- Primary source: https://www.stats.govt.nz/information-releases/wellbeing-statistics-2023/
- Data licence: CC BY 4.0
- Declared outbound hosts: www.stats.govt.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-30

## Files

The [Wellbeing statistics: 2023 release](https://www.stats.govt.nz/information-releases/wellbeing-statistics-2023/) was published on 25 September 2024 and updated on 26 March 2025. Its page data (`#pageViewData`) lists one ZIP, which holds:

- a CSV with `CA_code,VA_code,estimate,ASE,flag`, about 38,400 rows
- an XLSX "file descriptions" workbook that names each group (CA) and variable (VA) code

The CLI reads the names from that workbook on every run and finds each topic by its published name, not by a fixed code.

## Meaning of the columns

- `estimate`: percent of people, or a mean score for codes ending in M.
- `ASE`: absolute sampling error, "the 95% margin of error expressed as an absolute value".
- `flag`: blank is a relative sampling error under 30%, `*` 30 to 49.9%, `**` 50 to 99.9%, `***` 100% and over.
- `S` is suppressed for confidentiality and `...` is not applicable.

## Left out on purpose

- The "Overall life satisfaction" columns. One of them (C21M) holds mean life satisfaction out of 10 in the same column as percentages, so 7.2 there does not mean 7.2% experienced crime.
- The volunteering columns, which have no crime figures.

All 2,112 figures in the other 103 groups were read on 30 December 2026. The 12 regional crime figures match Table 17 of the release's Excel workbook.

## Later surveys

No 2024, 2025 or 2026 wellbeing release existed on 30 December 2026. When one is published, `PAGE` and `COLLECTED` in `scripts/cli.py` need updating. The 2021 release was republished with corrections on 26 March 2025 and is not read here.

## Terms

Stats NZ content is CC BY 4.0 unless stated otherwise. robots.txt asks for `Crawl-delay: 10`, which the CLI keeps. Nothing is cached.
