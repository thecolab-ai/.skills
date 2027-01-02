# Source notes

- Primary owner: New Zealand Petroleum & Minerals (NZP&M), Ministry of Business, Innovation and Employment
- Primary source: https://www.nzpam.govt.nz/maps-geoscience/geodata-catalogue
- Data licence: Crown copyright, reproduction allowed with accurate attribution
- Declared outbound hosts: gis.nzpam.govt.nz, www.nzpam.govt.nz (cited, not fetched)
- Access mode: public-api (ArcGIS REST)
- Authentication: none
- Last verified: 2026-12-30

## Layers

Under `https://gis.nzpam.govt.nz/server/rest/services/Public/GeodataCatalogue_Layers/FeatureServer/`. Counts are from 30 December 2026.

| Layer | Holds | Records | Key |
|---|---|---:|---|
| `4` | petroleum wells | 1,303 | `Title` |
| `5` | petroleum reports | 5,826 | `Report_ID` |

The CLI reads the whole layer, 2,000 records a page, and filters locally. `--near` and `--bbox` are run by the service with WGS84
input. The service says it is "updated as required".

## Traps

- **Dates.** Most are stored at 12:00 or 13:00 UTC and newer ones at 00:00. The UTC calendar date is the date meant: 3,445 of
  5,826 report end dates fall on 31 December in UTC and hundreds more on another month end. Shifting them to New Zealand time would
  give the wrong day.
- `1900-01-01` stands for "no date". The CLI returns null and lists the field in `placeholder_dates`. One 1900 well, Samuel
  Syndicate-9, may truly have started that year.
- Excluding the placeholder, 106 wells start on 1 January, mostly old ones, which suggests only the year is known.
- `Open_File` is `No` for 51 wells. Their public depth, status and result are null.
- 14 old wells have a depth of 0. The CLI returns null with a `check` note.
- Four wells and nine reports end before they start and MB-01A has a rig release date in 2028. These are returned with a `check` note.
- `Prospect_Field` is empty for 1,226 wells and has variants such as "Maui A", "Maui-A" and "Mahgahewa".
- `Permit` is "UNKNOWN" (case insensitive) for 199 wells and is returned as null.
- `Operator`, `Author` and `Summary` are never requested.

## Terms, checked 30 December 2026

- https://www.nzpam.govt.nz/about/copyright: Crown copyright material may be reproduced if acknowledged, accurate and not misleading.
- https://www.nzpam.govt.nz/maps-geoscience/geodata-catalogue: free public service, data "discoverable without needing to log in",
  no warranty.
- The map host has no robots.txt (HTTP 404). The catalogue website, geodata.nzpam.govt.nz, shows a human verification page to
  scripts, so it is not used.
