# Source notes

- Primary owner: Gas Industry Company
- Primary source: https://www.gasindustry.co.nz/data/resources/gas-production-and-consumption/
- Data licence: Free to reproduce if accurate, not misleading and acknowledged
- Declared outbound hosts: weblink.blob.core.windows.net, www.gasindustry.co.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-22

## Workbooks

Linked from <https://www.gasindustry.co.nz/data/resources/>, hosted on
`weblink.blob.core.windows.net/$web/`. Checked 22 December 2026.

| Command | File and sheet | Coverage |
|---|---|---|
| `production`, `users` | `ProductionConsumption.xlsx`: `Prod_Cons`, `Rep Major Users` | daily, 1 January 2018 to 20 December 2026 |
| `storage` | `AhuroaStorage.xlsx`: `Query1` | 1 January 2020 to 20 December 2026; older rows were supplied monthly |
| `retailers` | `RegistryStats.xlsx`: `Gains and Losses`, `Regional Gains and Losses`, `ACTC ICPs by Retailer` | monthly, March 2009 to November 2026 |

## Traps

- Dates are Excel serial numbers. Sort order differs between sheets.
- Blank cells are missing from the XML, so `workbook.py` places cells by reference.
- `Prod_Cons` mixes fields with users; the CLI separates them by a fixed list and
  fails if a listed name disappears. A newly added field would not appear until the
  list is updated.
- Months were checked against known brand mergers: MegaTEL's customers reached Nova
  in the row labelled April 2026.
- Active customers are registry status ACTC.
