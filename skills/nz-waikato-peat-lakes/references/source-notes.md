# Source notes

- Primary owner: Waikato Regional Council
- Primary source: https://services.arcgis.com/2bzQ0Ix3iO7MItUa/arcgis/rest/services/WDP_HEALTHY_RIV_FMU_LAKE/FeatureServer/0
- Declared outbound hosts: services.arcgis.com,services9.arcgis.com
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-30

- Lake units: `WDP_HEALTHY_RIV_FMU_LAKE/0`, the freshwater management units of the
  council's Healthy Rivers plan change, Waikato Regional Council,
  [CC BY 4.0](https://www.arcgis.com/home/item.html?id=7893168912834138bc405532251bf1ac).
- District overlay: `WaipaDistrictPlan_PeatLakeCatchmentAreas/0`, Waipā District Council,
  [CC BY 4.0](https://www.arcgis.com/home/item.html?id=708a7568c37b42c5b3200c0e957e4b61).
- District soils: `WaipaDistrictPlan_Soil_Classes/0`, Waipā District Council,
  [CC BY 4.0](https://www.arcgis.com/home/item.html?id=b63624a18b4b41e5b0d97810e3afb023).
- [Esri's terms](https://www.esri.com/en-us/legal/terms/web-site-service) forbid
  systematic harvesting. The service hosts answer HTTP 403 for robots.txt.
- Checked 2026-12-30: 57 lake units (33 peat, 15 riverine, 5 volcanic, 4 dune), 15
  overlay areas and 3 soil polygons, all read without a skip. All are edited
  irregularly, so no age is treated as out of date.
- The item text for the lake units says "1's take primacy over 2's and 3's".
- High class and other soil together cover the whole district (about 147,000 ha), so a
  point in none of them is outside it. Peat lies wholly on top of other soil: all 8 peat
  points in a grid of 56 returned both. The layer's `comments` field says "High Class Soil Map" on every
  record, whatever the class, and is left out. The overlay does not name its lakes.
- `Te_Koutu` is shown as `Te Koutu`. Other names are as published, without macrons.

## How answers are checked

`scripts/arcgis.py` first reads the layer's description: the fields this skill needs
must still exist, and the last edit date is taken from it. The source then counts the
matches, and the records are read in a fixed order and compared with that count. A
record without its name or number is skipped, counted and named in `meta`. A single
unreadable value becomes null with a line in the record's `issues`. The source
converts coordinates to WGS84. `scripts/checks.py` holds the offline stand-in source
used by the contract test.

Exit codes: 2 invalid input, 4 blocked or rate limited, 5 source unavailable, 6 source
changed or unreadable. An empty list exits 0, after a zero count from the source.
