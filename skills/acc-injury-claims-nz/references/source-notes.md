# Source notes

- Primary source: https://catalogue.data.govt.nz/dataset/acc-general-claims-data-update
- Outbound host: catalogue.data.govt.nz
- Authentication: none
- Last verified: 2026-12-22 (from a New Zealand network; the same site returned a bot challenge to a host in Europe)

## Workbooks

| Topic | Dataset page on data.govt.nz |
|---|---|
| general | `acc-general-claims-data-update` |
| sport | `acc-sports-injury-data` |
| falls | `falls-dataset-update` |
| motor | `acc-motor-vehicle-accident-data` |
| work | `acc-work-related-claims-data-updated` |
| concussion | `acc-concussion-tbi-data-update` |

The dataset's fixed id is looked up through the catalogue API, because the file address changes each year. The files
checked were extracted in July 2026 and cover ten years to 30 June 2026. Data is flagged as stale 460 days after the
newest year ended.

Each sheet stacks tables: a title, a heading for the columns, a row heading with column names, then rows. Unknown
headings, markers or title wording are error 6. So is a workbook without yearly gender, age and region tables.

## Yearly totals

ACC publishes no total row. The skill adds up the yearly table by gender, or by age for a year where the gender table has hidden
cells. Each claim appears once in either. If both have hidden cells the total is `null` and `at_least` gives the sum of
what is shown. This affects new road claims in 2019/20 and 2020/21.

## The shifted region headings

In the July 2026 sport workbook, tables 79 to 84 ("Active costs by region") carry the right dollars under the wrong
names from Hawke's Bay on. Compared with ACC's yearly table 63 for 2025/26:

| Region | Table 63 | Column with that name in table 80 |
|---|---:|---:|
| Bay of Plenty | $77.9m | $77.9m |
| Hawke's Bay | $35.8m | $30.6m (Taranaki's figure) |
| Taranaki | $30.6m | $53.9m (Manawatū-Whanganui's figure) |
| West Coast | $7.3m | $83.1m (Otago's figure) |
| Other or unknown | $30.2m | $35.8m (Hawke's Bay's figure) |

Table 63 is the right one: it agrees with table 70, which splits the same costs by region and top sports. The skill
always refuses the sport tables. For other topics it compares the region columns with the yearly region table and refuses
them if they differ by more than 1%. The general workbook passes.

## Error codes

2 bad input, 4 blocked, 5 source unavailable, 6 workbook or listing changed, 7 table left out because its labels are wrong.
