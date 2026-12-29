# Source notes

- Primary owner: City of Melbourne
- Primary source: https://data.melbourne.vic.gov.au/explore/dataset/trees-with-species-and-dimensions-urban-forest/
- Data licence: CC BY 4.0
- Declared outbound hosts: data.melbourne.vic.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The [portal robots.txt](https://data.melbourne.vic.gov.au/robots.txt) disallows automated access to the API paths used here (`User-agent: *`, `Disallow: /api/`). Check that your use is allowed.

Use the [Explore API catalogue](https://data.melbourne.vic.gov.au/api/explore/v2.1/catalog/datasets/trees-with-species-and-dimensions-urban-forest)
and its records endpoint. The portal gives monthly source updates and a
daily quality update frequency. The actual data_processed stamp was
22 September 2025 when verified. The CLI flags possible staleness after
62 days and never treats retrieval or the latest planting field as an
inventory update.

The source uses WGS84 geolocation. ODS in_bbox takes south, west, north,
east. The interface accepts west, south, east, north and checks returned
coordinates against these bounds. Paging uses asset ID order with 100
records per request. A changed total or short page prevents a result.

Fixture data is a trimmed catalogue and selected fields for three public
trees. The pre-2003 caveat comes from the source column descriptions.
The date on one record is later than the portal processing timestamp.
The diameter column lacks a clear unit and is omitted.
