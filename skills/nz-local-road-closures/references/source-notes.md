# Source notes

- Primary source: https://www.arcgis.com/ (public ArcGIS layers owned by each council)
- Declared outbound hosts: www.arcgis.com (item pages, links only), services-ap1.arcgis.com, services7.arcgis.com, services6.arcgis.com
- Authentication: none
- Last verified: 2026-12-22

| Council | Layer | Item page |
|---|---|---|
| Tararua | `tdc_ramm_road_status` | https://www.arcgis.com/home/item.html?id=0aa6fae8d0c74ee0b468bc0a7cfb109b |
| Gisborne | `GDC_Road_Closure_Lines` | https://www.arcgis.com/home/item.html?id=d7e21cccf3c346d4bd68b73239e2ace6 |
| Waitaki | `Current_Road_Closures_Public_View` | https://www.arcgis.com/home/item.html?id=f9537c3dcb654b94b4fd6238374cc74d |

Each command reads the layer description and its rows, one council after another: six
requests for all three. Lists were 9, 11 and 5 rows when checked.

## What the data does and does not say

- The layer edit time (`latest_data`) shows only that the sync ran. A feed that has not synced
  for 48 hours is flagged stale and the answer partial. Entries can be years old: one Tararua
  row was last changed in February 2023 and one Gisborne row in July 2023.
- Tararua: codes `RC`, `CHT` and `FWD` come with the council's text. Dates are NZ dd/mm/yyyy.
  `issue` is the description. `notes` can be left from an earlier stage and contradict it (Dittmer Road
  and Mangatuna Road on 22 December 2026), so it is returned apart as `other_notes`, or as the
  description when `issue` is blank.
- Gisborne: the `GDC_Road_Closure_Points` layer repeats the same roads, so only lines are read.
- Waitaki: there is no status column. `impact` is Planned, Unplanned or Caution. Its view also
  carries reopened rows (`isReopen = 1`), which are left out and counted in `warnings`.
  `EditDate` is the sync time, not the council's update, so it is not used.
- Staff columns (`added_by`, `chgd_by`) are never requested.
- Distances are to the nearest point of the mapped line, measured flat; good to a few metres locally.

## Councils left out

| Council | Reason |
|---|---|
| Whangārei, Ashburton | Disclaimer only, no reuse licence stated |
| Manawatū | No licence stated; status codes have no published key |
| Southland | No licence stated; unplanned layer lists every road, mostly with no status |
| Queenstown Lakes, Rangitīkei | Every Queenstown row says "No change"; Rangitīkei's detailed layer had one empty row |
| Emergency Management Otago | Licence bars other uses |

`tests/fixtures/source-sample.json` holds real rows under the licences above, trimmed to nine
rows and the first few map points.
