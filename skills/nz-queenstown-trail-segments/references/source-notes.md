# QLDC trail layer

- Layer 26, `Tracks_and_Trails`, of [QLDC Parks Assets](https://services1.arcgis.com/9YyqaQtDdDR8tupG/ArcGIS/rest/services/QLDC_Parks_Assets/FeatureServer/26)
- Authentication: none. Last verified: 2026-12-30
- Licence: CC BY 4.0, stated on the [ArcGIS item](https://www.arcgis.com/home/item.html?id=ee6454c046504704a2cd64706850416b). Suggested credit: "Contains data sourced from Queenstown Lakes District Council, licensed under CC BY 4.0."
- `services1.arcgis.com/robots.txt` answers 403. Esri's terms rule out systematic harvesting, so each command reads only this one layer.

On 30 December 2026 the layer held 1,427 records, 1,414 of them in use (`ASSTAT='02'`). The other 13 are "To Be Determined" and are left out. All 1,414 were parsed.

| Output | Field | Notes |
|---|---|---|
| `average_width_m` | `AVWIDTHM` | metres. 0 and anything over 20 is withheld and flagged. Record 1369 says 2000 |
| `length_m` | `LENGTHM` | metres, rounded to two places |
| `cycle_grade` | `CYCLEGRADE` | codes 01 to 06 are Grades 1 to 6, 07 is a walking track. Blank on about 60% of records |
| `surface` | `SURFACE` | 19 council values |
| `track_type` | `SUBTYPE` | a few records hold the word `Other` in place of a code |
| `register_operating_field` | `OPSTAT` | Open or Closed, seldom changed |

Labels are read from the layer's own value lists on each run. A code without a label is shown as it is.

Trail names that are staff placeholders ("TEST FROM OFFICE") are left out and flagged. Staff names, notes, contractors and asset numbers are never requested. Dates are UTC milliseconds, shown in New Zealand time.

The fixture is eleven trimmed live records and one shortened line, CC BY 4.0, Queenstown Lakes District Council. One placeholder name was replaced.
