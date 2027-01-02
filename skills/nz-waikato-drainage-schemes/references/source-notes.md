# Source notes

- Primary owner: Waikato Regional Council
- Primary source: https://services.arcgis.com/2bzQ0Ix3iO7MItUa/arcgis/rest/services/WDP_RACS_LDS_SCHEME/FeatureServer/0
- Declared outbound hosts: services.arcgis.com
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-30

- Layers of the council's ArcGIS organisation, all CC BY 4.0:
  [schemes](https://www.arcgis.com/home/item.html?id=d1544e4bff104a5996190d4298303144)
  `WDP_RACS_LDS_SCHEME/0`,
  [rating differentials](https://www.arcgis.com/home/item.html?id=41fbd38eb8514077ae67987f972284ec)
  `WDP_RATING_LDS_DIFFERENTIAL/0` and
  [drains](https://www.arcgis.com/home/item.html?id=d7ddc3c738b246218dc52bcbfd99600c)
  `WDP_RACS_LDS_DRAIN/0`.
- [Esri's terms](https://www.esri.com/en-us/legal/terms/web-site-service) forbid
  systematic harvesting. The service host answers HTTP 403 for robots.txt.
- Checked 2026-12-30: 92 scheme areas, 3,912 rating areas and 1,477 drains, all read
  without a skip. Last refreshed 30 December 2026.
- Drain descriptions often hold landowner names, and one supervisor field holds a
  person's name. Neither is shown. Only the fixed remark "Not Currently Administered by
  Council" is passed on.
- Scheme districts are published with list numbers such as `07) Rotokauri`. The number
  is dropped in `district`.
- "None" and "NOT SPECIFIED" become null. Three drains have a length of 0 at the source.
  They are shown as null with an issue.
- The recorded length and the length of the mapped line differ by over 300 m for some
  drains.
- `SPATIAL_EDIT_DATE` is blank for most drains. Its newest value is from 2015.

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
