# Source notes

- Owner: Ministry for Cities, Environment, Regions and Transport (formerly the Ministry of Housing and Urban Development)
- Page: https://www.hud.govt.nz/stats-and-insights/property-and-sales-statistics/about-the-dashboard
- Underlying data: District Valuation Roll records from councils, supplied by LINZ
- Data licence: CC BY 4.0, https://www.mcert.govt.nz/copyright/
- Outbound host: www.hud.govt.nz, which had no robots.txt (HTTP 404)
- Authentication: none
- Update cadence: monthly
- Last verified: 2026-12-22

## Finding the file

The page links one XLSX whose name holds the edition and whose `?m=` token changes with the content. The CLI reads the page on every run and stops if it finds no link or more than one.

## Cache

Each edition is an `edition-*` folder holding `workbook.xlsx` and a `record.json` with the writer, folder name, source URL, retrieval time and SHA-256. Before a new edition is saved, every row and every column any command uses is read and checked by the same code the commands use. If anything is unreadable, the command stops, the new file is not kept and the old edition stays. After a good edition is saved, older folders are removed only if their record and hash still match. Anything else in the cache directory is left alone, including edited or half-written editions.

## Workbook layout (September 2026 edition)

| Sheet | Used | Series | Columns read |
|---|---|---|---|
| Sales | `price`, `areas` | Monthly, 3-Month rolling, 12-Month rolling | sales count, lower quartile, median, upper quartile |
| House Price Index | `index` | Monthly, 3-Month rolling | index, annual change and sales used, for all homes and four quartiles |
| Sales composition | no | | |

`meta.latest_data` is the newest period in the requested series.

## Traps

- **Columns move.** The index sheet changed from long to wide between the June and September 2026 editions. Columns are matched by header name, and a missing one stops the command.
- **Empty cells are absent** from the XML, so each cell's reference decides its column.
- **Periods mark the last month.** The September 2026 3-month count (16,366) equals July plus August plus September.
- **Annual change is blank for falls.** In this edition, all 18,582 falls in the all-homes index had a blank annual change, and no rise did. Every published value equals the index divided by its value a year earlier, minus one. The CLI uses that sum for blanks and labels it `calculated`.
- **"Percent" is a fraction.** The annual change column holds 0.041 for 4.1%. The CLI converts it, and stops if a published value ever disagrees with the index.
- **Label-only rows.** Two rows have an area name but no period or figures. They are skipped.
- **Quartile order.** The Sales composition headers call quartile 1 low and quartile 4 high. The workbook says quartiles come from each home's current council value.
- Sales are single-property, freehold, open-market sales of residential houses, flats and apartments.
