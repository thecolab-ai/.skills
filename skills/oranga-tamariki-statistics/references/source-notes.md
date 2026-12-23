# Source notes

- Primary source: https://www.orangatamariki.govt.nz/about-us/information-releases/statistics-about-how-we-work-with-children/
- Outbound host: www.orangatamariki.govt.nz (its robots.txt allows both paths used here)
- Authentication: none
- Last verified: 2026-12-22
- Terms: https://www.orangatamariki.govt.nz/about-this-site/copyright/

The workbook checked was `Key-data-tables-v2.xlsx`, dated 22 August 2025, covering 2013/14 to 2024/25. No 2025/26
version was linked on 22 December 2026. Data is flagged as stale 430 days after the newest year ended.

The site answers some automated requests with a bot challenge at HTTP 200. The skill reports that as blocked.

## Worksheets

| Measure | Worksheet |
|---|---|
| `reports-of-concern`, `reports-of-concern-children` | Total Reports of Concern, RoC Distinct Summary |
| `further-action`, `further-action-children` | Further Action Required Sum, FAR Distinct Summary |
| `care-fgc`, `care-fgc-children` | Family Group Conf -C&P, Distinct FGCs -C&P |
| `youth-justice-fgc`, `youth-justice-fgc-children` | Family Group Conf - YJ, Distinct FGCs - YJ |
| `in-care` | Custody of the CE |
| `entries-to-care`, `baby-entries-to-care` | Total entries to custody, Distinct entries 0-12mth old |

`YJ/Other` and `CP/Other` are cases held by a youth justice or a care and protection site, or not yet given to a site.

## Marks in the source

- `S` (sometimes `s`): the notes say some figures of 5 or fewer linked to a region are suppressed. Not all are, so small
  numbers do appear. The skill passes on what is published and never fills in what is not.
- `-`: not explained in the notes. The skill does not treat it as zero.

## Faults in the source

- In "Distinct FGCs - YJ", the 2013/14 Māori and Māori-Pacific columns look swapped (159 and 1,658; the next years are
  the other way round). The skill withholds both for that year.
- In "Distinct entries 0-12mth old", the 2023/24 total is 157 in three tables and 161 in the region table. The skill
  shows the figure asked for and warns that they disagree.
- "Custody of the CE" prints a second national total that includes warrants (4,027 against 4,023 in June 2025). The
  skill leaves it out so the two are not confused.

## Error codes

2 bad input, 4 blocked, 5 source unavailable, 6 page or workbook changed.
