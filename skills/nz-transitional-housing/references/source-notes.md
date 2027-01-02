# Source notes

- Owner: Ministry for Cities, Environment, Regions and Transport (the housing website still uses the hud.govt.nz address)
- Page: https://www.hud.govt.nz/stats-and-insights/the-government-housing-dashboard/further-information
- Data licence: CC BY 4.0, https://www.mcert.govt.nz/copyright/, except third-party material
- Outbound host: www.hud.govt.nz, which had no robots.txt (HTTP 404)
- Authentication: none
- Update cadence: monthly, with revisions
- Last verified: 2026-12-30 against the November 2026 edition, and against the dashboard itself (Housing First 2,799 housed and 1,114 waiting, Rapid Rehousing 530 waiting, Sustaining Tenancies 4,952)

## Finding the file

The page links one `Housing-dashboard-data-download-<month>.xlsx` (about 11 MB). Its `?m=` value is the SHA-1 of the file, which the CLI checks, so a cut-off download is an error. Nothing is cached.

## Workbook layout

| Sheet | Used for | Rows read |
|---|---|---|
| Transitional housing | national and regional places | `Contracted Places`, `Total`, from June 2017 |
| Key stats by TA | council places | `Contracted Places`, `Total`, `Territorial Authority`, from March 2021 |
| Supported housing | households | `Housing First` and `Rapid Rehousing` (`Households Currently Housed`, `Households Waiting to be Housed`), `Sustaining Tenancies` (`Households Currently in Service`) |

## Traps

- The declared sheet size is `A1`, and empty cells are absent, so each cell's reference decides its column.
- Values are text. `S` is suppressed and `NA` is not available. Both become `null` with a note.
- `Key stats by TA` repeats the regions and suppresses two of them. Regional figures therefore come from the `Transitional housing` sheet, which shows them.
- Regions are the ministry's own (`Central`, `East Coast`, `Southern`, `West Coast Tasman`), not regional council areas.
- Auckland is `Auckland City` in the council sheet. It has the same count as the region.
- Places depend on contract dates, so past months can change.
- The workbook's regional emergency housing `Distinct Clients` are all zero while the national row is not, so this skill does not use that sheet.

## Definitions from the page

- A transitional housing place is a physical space for a household plus support from a provider. One property can hold several places.
- Currently housed: households that are housed and still engaged with the programme's providers.
- Currently in service (Sustaining Tenancies): households currently engaged and supported.
