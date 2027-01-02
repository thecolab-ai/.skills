# Source notes

- Primary owner: Toitū Te Whenua Land Information New Zealand
- Primary source: https://services.arcgis.com/xdsHIIxuCWByZiCB/arcgis/rest/services/NZ_Imagery_Survey_Status_View/FeatureServer/0
- Declared outbound hosts: services.arcgis.com
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-30

- Layers, all in the LINZ ArcGIS organisation on `services.arcgis.com`:
  `NZ_Imagery_Survey_Status_View/0` (projects), `NZ_Imagery_Survey_Index_view/0`
  (published imagery), `Elevation_Surveys_Map/0` (LiDAR).
- Terms: each item says "Toitū Te Whenua Land Information New Zealand and CC BY 4.0"
  ([projects](https://www.arcgis.com/home/item.html?id=fdfd437071e2455ea366580baca707a6),
  [imagery](https://www.arcgis.com/home/item.html?id=10fffaee2ad24408b33d4f293984c384),
  [LiDAR](https://www.arcgis.com/home/item.html?id=ea916bec1823429fa9be4c56ec521512)).
- [Esri's terms](https://www.esri.com/en-us/legal/terms/web-site-service) forbid
  systematic harvesting. The service host answers HTTP 403 for robots.txt.
- Checked 2026-12-30: 16 projects, 303 imagery surveys and 115 LiDAR surveys, all read
  without a skip. LINZ updates them as projects move, with no fixed schedule.
- `--name` reads each short list whole and matches locally, so macrons and
  apostrophes do not matter. `--at` is a point-in-area test made by the source.
- `last_updated` is a timestamp, shown in New Zealand time. Flight dates and release
  quarters are text and are passed on unchanged.
- "N/A" and blank links become null.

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
