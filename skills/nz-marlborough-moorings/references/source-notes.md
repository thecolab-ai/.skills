# Source notes

- Primary source: https://gis.marlborough.govt.nz/server/rest/services/OpenData/OpenData2/MapServer/14
- Declared outbound hosts: gis.marlborough.govt.nz
- Authentication: none
- Last verified: 2026-12-30

The layer's description says "Moorings layer as created overnight using data from the RESC system". The
[catalogue item](https://www.arcgis.com/home/item.html?id=d18320eb891c42c2ac5a18ba97d70576) says "Data updated daily"
and "CC BY 4.0". The GIS host has no robots.txt (404).

- **Size on 30 December 2026:** 3,670 records, one for each mooring number. 2,921 are active, 163 surrendered,
  119 expired, 32 lapsed, 3 cancelled and 1 transferred. 431 have no status: 198 processing, 197 withdrawn or closed, 36 refused.
- **Identifiers** are text. Consent numbers look like `071149.01`, or `MLB910230.01` for older ones.
- **Units** come from the field names in the layer, such as "Swing Circle Radius (m)" and "Weight of Mooring Block (kg)".
- **Dates** are milliseconds. The layer states the Pacific/Auckland zone, and every expiry is midnight there.
- **Known oddities:** 23 records have less depth at mean high water than at mean low water springs. 56 records have a low water
  depth of 0, 27 a swing radius of 0 and 33 a block weight of 0. Values are passed on as they are.
- **Left out:** `ApplicantNames`, `VesselName`, `VesselType` (it holds at least one phone number) and `PropertyFilesLink`. They are never requested.
- **Reading:** a count, then pages of up to 1,000 in `OBJECTID` order. A count that differs from the records received is
  an error. `OBJECTID` changes at each rebuild and is not returned.

Fixtures are 10 real records without the fields left out above.
