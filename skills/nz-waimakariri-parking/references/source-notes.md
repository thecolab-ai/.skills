# Source notes

- Primary owner: Waimakariri District Council
- Primary source: https://gisservices.waimakariri.govt.nz/arcgis/rest/services/Parking/Waimakariri_District_Council_Parking/MapServer
- Data licence: CC BY 4.0, stated in the council's OpenMaps disclaimer (ArcGIS item a2b9725b83064b7d852fc8e6ebdab615)
- Declared outbound hosts: gisservices.waimakariri.govt.nz
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-30

| Layer | Content on 2026-12-30 |
|---|---|
| 4 | 136 mobility parks, the same ones as in layer 5, so not read |
| 5 | 155 points: 136 mobility, 9 loading, 4 EV, 4 authorised (all motorcycles), 2 with no type |
| 6 | 75 street sections: time limits, 3 loading, 2 no stopping, 1 for buses |
| 7 | 11 car parks |

- All three layers are read in full with `outSR=4326` and filtered here. A missing or repeated page
  is an error.
- Layer 6 spells its hours field `applicabe_hours`. Fees are `parking_fee` in layer 6 and
  `parking_fees` in layer 7. All fees were empty.
- Two points hold the word `None` as their type. It is read as not given.
- One time limit is `15` without a P. It is passed on with no minutes, because its unit is not stated.
- The schedule date comes from the layer descriptions, "updated March 2023". Layer 7 rows also have an
  edit time, 28 June 2026 (UTC) on every row. That looks like a bulk load, so it is not shown as a date of the data.
- Layer 7 also has staff user names and job notes. They are never asked for.
- Shapes are converted from ArcGIS to GeoJSON order, longitude first.
- robots.txt on the host is a 404.
