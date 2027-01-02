# Source notes

- Primary owner: NZ Transport Agency Waka Kotahi
- Primary source: https://services.arcgis.com/CXBb7LAjgIIdcsPt/arcgis/rest/services/Freight_HighProductivityMotorVehicleRoutes_MOUAgreed/FeatureServer
- Declared outbound hosts: services.arcgis.com
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-30

- Publisher: NZ Transport Agency Waka Kotahi. Maintained with Beca and WSP Opus.
- Layers: `Freight_HighProductivityMotorVehicleRoutes_MOUAgreed/FeatureServer`,
  0 for state highways and 1 for local roads.
- Terms, from the [item page](https://www.arcgis.com/home/item.html?id=1565d36e5a3e415c983883a070667a9c):
  "Crown Copyright: New Zealand Transport Agency 2024". It may be passed on. Uses
  should state when it was acquired and that it may be out of date. No warranty.
- [Esri's terms](https://www.esri.com/en-us/legal/terms/web-site-service) forbid
  systematic harvesting. This skill makes small lookups one at a time.
- `services.arcgis.com/robots.txt` answers HTTP 403, so there are no crawler rules to read.
- Checked 2026-12-30: 7,911 state highway and 5,811 local road sections, all
  `MOU Agreed`. Every record was read by the parser without a skip. The layer also
  allows `MOU In Discussion` and `Non Approved`.
- 152 highway and 314 local road sections have a comment.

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
