# Source notes

- Primary source: https://gis.marlborough.govt.nz/server/rest/services/OpenData/OpenData2/MapServer/4
- Declared outbound hosts: gis.marlborough.govt.nz
- Authentication: none
- Last verified: 2026-12-30

The layer is "Food Premise Licences" on the council's ArcGIS server. Its description says that locations are "generated
overnight from coordinates and data stored in CI". The
[catalogue item](https://www.arcgis.com/home/item.html?id=971d8b0e1e2e4438af8c0925046c511d) says "Data updated daily"
and "CC BY 4.0". The GIS host has no robots.txt (404).

- **Fields:** `Name`, `Address`, `Description` and a point. There are no licence numbers or dates. `OBJECTID` is
  renumbered at each rebuild, so it is used for paging only and not returned.
- **Size on 30 December 2026:** 382 records. 356 are food (317 Food Control Plan, 10 National Programme 1,
  10 National Programme 2, 19 National Programme 3), 24 are camping grounds and 2 are funeral directors.
- **Reading:** the whole layer is read each time (a count, then pages of up to 1,000 in `OBJECTID` order) and matched here.
  A count that differs from the records received is an error, never a short list.
- **Addresses** end in " .", which is removed. 40 or so records use the unnumbered "Seymour Street Blenheim", with
  points from Blenheim to Waikawa. Two records for one business can share an address and differ in position.
- **New licence types:** one that mentions food or a national programme is included. Others are counted as not food.

Fixtures are 13 real records, all businesses.
