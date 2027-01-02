# Source notes

- Primary owner: NZ Transport Agency Waka Kotahi
- Primary source: https://services.arcgis.com/CXBb7LAjgIIdcsPt/arcgis/rest/services/National_Road_Centreline_Road_Controlling_Authority_data/FeatureServer/0
- Declared outbound hosts: services.arcgis.com
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-30

- Layer: `National_Road_Centreline_Road_Controlling_Authority_data/0`, about 140,800
  records, on NZTA's public ArcGIS organisation. Terms:
  [CC BY 4.0](https://www.arcgis.com/home/item.html?id=4b6d67464e6a4dbab432d6c82c0d6d60).
  NZTA's note of October 2018 says that 76% of the councils' data was in and that it was
  still working with the others.
- [Esri's terms](https://www.esri.com/en-us/legal/terms/web-site-service) forbid
  systematic harvesting. The service host answers HTTP 403 for robots.txt.
- Checked 2026-12-30: a spread of 6,000 current records read without a skip.
  58 council areas are present.
- Retired records stay in the layer. Only those with a `retiredDate` in the future
  (2500 for a current record) are used.
- `TAName` also holds `RAMM StateHighways` (a copy of the highway network) and
  `ONF DOC NZ` (no surfaces). Both are left out.
- `assetRCAID`, shown as `managed_by`, has over 130 spellings such as `Local Authority`,
  `Roading`, `Private` or `Parks`. State highways are recognised by `Crown`, `NZTA` or
  Transit labels, or by a name that starts with `STATE HIGHWAY`. `Crown` also covers a
  few other roads, so left-out sections are always counted.
- The geometry is the start and end point, not the line of the road.
- Field meanings (metres, dates) are from NZTA's published
  [field descriptions](https://www.arcgis.com/sharing/rest/content/items/3cce0b8cd11a494bafc4aa8f7724c1d9/data?f=json).
- The source calls Whanganui `Wanganui District`. Both spellings work.
- The layer is marked possibly out of date after 75 days without an edit.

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
