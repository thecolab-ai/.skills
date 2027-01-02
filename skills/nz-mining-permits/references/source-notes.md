# Source notes

- Primary owner: New Zealand Petroleum & Minerals (NZP&M), Ministry of Business, Innovation and Employment
- Primary source: https://www.nzpam.govt.nz/maps-geoscience/minerals-webmaps
- Data licence: Crown copyright, reproduction allowed with accurate attribution
- Declared outbound hosts: gis.nzpam.govt.nz, www.nzpam.govt.nz
- Access mode: public-api (ArcGIS REST) and one web page
- Authentication: none
- Last verified: 2026-12-30

## Layers

Under `https://gis.nzpam.govt.nz/server/rest/services/Public/`. Counts are from 30 December 2026.

| Layer | Holds | Records | Key |
|---|---|---:|---|
| `Permits_Minerals_Layers/FeatureServer/1` | current mineral permits | 1,093 | `Permit_Number` |
| `Permits_Minerals_Layers/FeatureServer/0` | applications for new mineral permits | 183 | `Application_ID` |
| `Permits_Petroleum_Layers/FeatureServer/1` | current petroleum permits | 33 | `Permit_Number` |
| `Permits_Petroleum_Layers/FeatureServer/2` | applications for new petroleum permits | 8 | `Application_ID` |

The CLI reads the whole of each layer it needs, 2,000 records a page, and filters locally. `--near` and `--bbox` are run by the
service (`esriSpatialRelIntersects`, WGS84 input). `relinquished` reads
https://www.nzpam.govt.nz/permits/minerals/land-available, which NZP&M updates about once a fortnight.

## Traps

- Applications are layer 0 for minerals but layer 2 for petroleum.
- Dates are midnight UTC of the calendar date itself. Converting them to New Zealand time is harmless; converting to a time zone
  behind UTC would give the day before.
- Permit numbers are text. Application IDs add a suffix, such as `61234.01`. Three fast-track applications have no permit number.
- Areas are text in hectares (`Ha`) or square kilometres (`SQKM`). The CLI returns numbers with `ha` or `km2`.
- `Permit_Status_Date` is not always when the status began. Permit 57108 is "Subsequent Permit Pending" with a status date of 2015,
  though the application that follows it arrived in 2025.
- Some permits list minerals as "All metallic minerals", "All minerals in this group" or "Conventional Petroleum".
- Missing details: region for petroleum permits 60403 and 61038; expiry for fossicking area 42033; minerals for 11 ancillary coal
  mining licences; operation name for about 130 permits.
- Several gold fossicking areas are "Active" with an expiry date of 18 September 2026. NZP&M does not explain this.
- The service reports errors inside an HTTP 200 reply.
- `Owners`, `Operator` and `Share_Percentage` hold personal names and are never requested.

## Terms, checked 30 December 2026

- https://www.nzpam.govt.nz/about/copyright: Crown copyright material may be reproduced if acknowledged, accurate and not misleading.
- https://www.nzpam.govt.nz/maps-geoscience/minerals-webmaps: "Any use of the data or information supplied should state when the
  data or information was acquired and that it may now be out-of-date."
- The map host has no robots.txt (HTTP 404). The main site allows the page used and asks for five seconds between requests; each
  command fetches it once.
