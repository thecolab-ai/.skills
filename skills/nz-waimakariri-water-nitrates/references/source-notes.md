# Source notes

- Primary owner: Waimakariri District Council
- Primary source: https://gisservices.waimakariri.govt.nz/arcgis/rest/services/3Waters/Water_Supply_Serviced_Area_Nitrate_Reporting/MapServer
- Data licence: CC BY 4.0, stated on the council's ArcGIS item 1bf2d451cd0647cfbeccda1ab6cb35b4
- Declared outbound hosts: gisservices.waimakariri.govt.nz
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-30

Table 2 of the map service holds the samples. On 2026-12-30 it had 1,037 rows dated 2022-08-22 to
2026-11-24, for 13 supplies. All are `Nitrate-N` in `g/m3`, with `MAV_Value` 11.3.

- The whole table is read, 1,000 rows at a time, and filtered here. The service sets
  `exceededTransferLimit` while more rows remain. A missing or repeated page is an error.
- `Date` is a plain date with no time.
- Layer 0 has the 13 supply areas. It is not read: it adds only boundaries and staff user names.
  Its description says values "are an average from multiple sampling sites", but table 2 lists each
  bore or plant on its own.
- Treatment plants appear from October 2026. Earlier samples are from bores.
- The service answers some faults with HTTP 200 and an `error` object. That becomes a clear error.
- robots.txt on the host is a 404.
