# Source notes

- Owner/source: New Zealand Police, `https://www.police.govt.nz/.../policedatanz`
- Primary source: https://www.police.govt.nz/about-us/publications-statistics/data-and-statistics/policedatanz
- Authentication: none
- Last verified: 2026-12-22
- Presentation: Police-owned catalogue pages embedding workbooks hosted at `public.tableau.com`
- Access: public and read-only; monthly update on the last working day; CC BY 4.0

`datasets` finds the official reports and `definitions` gives the source's RCVS/RCOS scope and update
cadence.

## Statistics export

`https://public.tableau.com/views/<workbook>/<view>.csv?:showVizHome=no`

| Measure | Workbook | Table1 | Table2 | District filter |
|---|---|---|---|---|
| victimisations | `Victimisations` | district by year, from 2018 | offence by year | `Police District` |
| proceedings | `OffenderProceedings` | district by year, from 2016 | offence by year | `Police Districts` |
| demand | `DemandandActivity` | district by month, 36 months | type by month | `Police District/Region` |

Tested on 2026-12-22:

- `Table1` honours a district filter but the CLI never needs one: the district is a column.
- `Year of Year Month` and any unknown name are ignored without an error. A wrong value returns an empty file.
- Both tables have an `All` category and an `All` period. `All` periods include part years, so they are dropped.
- `Demographics` returns offence totals only, with no age, sex or ethnicity, so `demographics` stays unsupported.
- `UniqueVictims` and `VictimisationsPoliceStations` have no `Table1` view (404) and are not read.
- `robots.txt` allows these paths and asks for 10 seconds between requests.
- `/profile/api/single_workbook/<workbook>` gives `allowDataAccess` and the publish date.

Recorded victimisations and proceedings do not measure all underlying crime. The Tableau reports' suppression, rounding and privacy rules remain authoritative. Do not attempt re-identification or produce person/address-level or predictive-policing outputs.
