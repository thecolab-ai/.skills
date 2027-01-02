# Source notes

- Primary owner: Palmerston North City Council
- Primary source: https://services.arcgis.com/Fv0Tvc98QEDvQyjL/arcgis/rest/services/TRANSPORT_CYCLENETWORK/FeatureServer/0
- Declared outbound hosts: services.arcgis.com
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-30

- Layer: `TRANSPORT_CYCLENETWORK/0`, Palmerston North City Council.
- Terms: CC BY 4.0 with written credit, on
  [the item](https://www.arcgis.com/home/item.html?id=7cfc644d8c1b47d186b5c063b5d77581)
  and in the [council's terms](https://www.pncc.govt.nz/SiteInfo/TermsConditions).
- The service host answers HTTP 403 for robots.txt.
- Checked 2026-12-30: 183 sections, 159 existing and 24 proposed, all read without a
  skip. One has no name. 37 existing sections are marked `Needs upgrading`.
- The layer also has a `LENGTH` column. It is empty for 39 sections and differs from the
  mapped line for others, so `length_m` uses the line's own length, in NZTM metres.
- Capitals vary (`Shared Path`, `Shared path`), and values are passed on as published.
- Programme numbers, phases and road classes are not returned.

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
