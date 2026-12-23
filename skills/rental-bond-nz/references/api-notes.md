# rental-bond-nz API notes

## Bond files

- Index page: https://www.tenancy.govt.nz/about-tenancy-services/data-and-statistics/rental-bond-data/
- File names change with each release, so the CLI reads this page every time and picks the newest link for each scope. It never falls back to a remembered file.
- Monthly files have `Time Frame`, `Location Id`, `Location`, bond counts and rent columns. Quarterly files have `TimeFrame` (`d/mm/yyyy`), `Location Id`, `Dwelling Type`, `Number Of Beds` and the same measures, with no area names.
- The page also links a ZIP of quarterly data for 1993 to 2019. The CLI lists it under `datasets` but does not read it.
- `Median Rent`, `Upper Quartile Rent` and `Lower Quartile Rent` are weekly rents. The page says Tenancy Services has developed geometric means and synthetic quartiles because real rents cluster on round numbers.

## Area names

Quarterly `Location Id` values are SA2 codes; the page says they use the 2019 definitions. `sa2-2018-names.csv` holds all 2,253 codes and names from the Stats NZ [Statistical Area 2 2018 layer](https://services2.arcgis.com/vKb0s8tBIA3bdocZ/arcgis/rest/services/Statistical_Area_2_2018/FeatureServer/0), retrieved 22 December 2026. It names 1,951 of the 1,955 real codes in the November 2026 file. The other four (170801, 170802, 171801, 171802) come from later boundary splits and are shown as codes. `-99` is all areas and `NULL` is unknown.

## Market rent

- Page: https://www.tenancy.govt.nz/rent-bond-and-bills/market-rent/?location=Auckland+-+Avondale&action_doSearchValues=Find+Rent
- The older `updateMarketValueLocation` and `suggestLocations` addresses return HTTP 404.
- The page answers in one of three ways: a table, a list of suggestions, or "no results".
- Trap: it ignores a city that doesn't match. `Auckland - Karori` returns Karori in Wellington, so the CLI compares the heading with the request and refuses a mismatch.
