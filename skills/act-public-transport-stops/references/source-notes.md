# Source notes

- Primary owner: Australian Capital Territory
- Primary source: https://services1.arcgis.com/E5n4f1VY84i0xSjy/ArcGIS/rest/services/Transport_Canberra_Stop/FeatureServer/0
- Data licence: CC BY 4.0, ACTmapi terms and disclaimer apply.
- Declared outbound hosts: services1.arcgis.com, www.actmapi.act.gov.au (terms link only)
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

ArcGIS REST GET. Fetch all object IDs, then ordered pages of up to 2,000 records, verifying exact ID slices, transfer flags, distinct stop IDs and a common extract epoch in milliseconds. Cap at ten pages. One stale or missing page must never produce a complete answer. The extract time is the source timestamp, distinct from layer edits. On 23 December 2026 both pages reported a September extract. All wheelchair boarding fields were blank.

The four fixture features select one of each stop type from that extract. Transport Canberra Stop from ACTmapi ©Australian Capital Territory, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). [Terms and disclaimer](https://www.actmapi.act.gov.au/terms-and-conditions). Source linked above. Selected attributes and WGS84 point coordinates.
