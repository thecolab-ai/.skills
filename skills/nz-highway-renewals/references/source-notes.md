# Source notes

- Primary owner: NZ Transport Agency Waka Kotahi
- Primary source: https://services.arcgis.com/CXBb7LAjgIIdcsPt/arcgis/rest/services/ForwardWorks_ProgrammeDetails_view/FeatureServer/0
- Declared outbound hosts: services.arcgis.com
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-30

- Layer: `ForwardWorks_ProgrammeDetails_view/0`, NZTA's public ArcGIS organisation.
- Terms, on [the item](https://www.arcgis.com/home/item.html?id=22682afc25574d56afb3ac24f1df49da):
  provided "as is" with no warranty of accuracy or completeness, and any use "should state
  when the data or information was acquired and that it may now be out-of-date".
- [Esri's terms](https://www.esri.com/en-us/legal/terms/web-site-service) forbid
  systematic harvesting. The service host answers HTTP 403 for robots.txt.
- Checked 2026-12-30: 9,375 sections, all read without a skip. Years 2026/27 to
  2028/29, 20 networks, three treatments. Loaded 1 December 2026.
- `financialYear` is published as `26/27` and shown as `2026/27`.
- `SH` is text. One record, in Southland, has highway `E` and no reference station.
- 27 sections appear twice with the same position, treatment and year. Both are shown.
- `locFrom` and `locTo` carry no unit at the source. The published line lengths show
  that they are metres.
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
