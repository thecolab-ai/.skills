# Source notes

- Primary owner: Environment Canterbury
- Primary source: https://www.ecan.govt.nz/data/water-quality-data/
- Site list: https://www.cic.govt.nz/services/environmental-data/water-quality-data
- Data licence: CC BY 4.0 (https://www.ecan.govt.nz/document/download?uri=3957205)
- Declared outbound hosts: www.cic.govt.nz, www.ecan.govt.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-30

A lookup reads the council's page for the 22 site names and IDs, then one CSV file for each
matching site from `/data/water-quality-data/exportallsample/<site ID>`. A file is about 100 KB.

## The CSV

- Two lines give the site ID and name. The third has the headings: Site ID, SampleID, Collection
  Date, Measurement, Value, Units. An unknown ID gives headings only.
- Dates look like `14-Sep 2026 15:10pm`. The hour is already in 24-hour form, so `am` and `pm` are
  dropped. `00:00` is used where no time was recorded.
- Values carry `<` or `>` when the laboratory could only give a limit.
- `C` is degrees Celsius. pH has an empty unit.

On 2026-12-30 all 28,493 results of the 22 sites were read, dated 5 April 2005 to 14 September 2026.

Environment Canterbury's map catalogue lists about 90 sampling places around the islands. It is
not used, because it mixes in one-off, historic and private household places. robots.txt on the
Environment Canterbury site excludes `/data/rainfall-data/RainfallData` and `/search` only.
