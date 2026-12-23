# Source notes

- Primary source: https://gis.ecan.govt.nz/arcgis/rest/services/Public/Resource_Consents_Active/MapServer
- Authentication: none
- Last verified: 2026-12-22
- Hosts: `gis.ecan.govt.nz` (Canterbury), `services.arcgis.com` (Waikato),
  `services1.arcgis.com` (Bay of Plenty), `services2.arcgis.com` (Northland, and
  Stats NZ's `Regional_Council_2025/0`, CC BY 4.0, for which region a place is in)

## Layers

| Council | Takes | Allocation | Updated |
|---|---|---|---|
| Waikato | `WDP_ALLOC_IRIS_WATER_TAKE_SEASONAL/0`, authorisations only | `WDP_ALLOC_IRIS_AQUIFER/0` | Nightly |
| Bay of Plenty | `ConsentPointAccela_SurfaceWaterAllocation/0` | `GroundwaterManagementUnit_Primary/0` | Nightly |
| Canterbury | `Resource_Consents_Active/14` (surface) and `/4` (groundwater) | `PlanningZones/2` and `/15`, names only | Not stated |
| Northland | `WAT_Indicative_Surface_Water_Allocation_2026/12` | `WAT_Indicative_Groundwater_Allocation_2026/10` and `WAT_Indicative_Surface_Water_Allocation_2026/13` | April 2026 |

`data_updated` is the layer's own last edit time. Nightly layers are marked
`STALE` after 14 days and Northland's after 400 days.

## Units

- Waikato states no units. Rate, daily and annual fields agree with each other
  as m3/s, m3/day and m3/year.
- Bay of Plenty's `MaxAbstractionRate` has no unit, but equals the layer's
  litres-per-second fields in 275 of 278 rows; the other three hold no such figure. Allocation is in million m3 a year.
- Canterbury states no units. The largest take is 560,000 with a one-day volume
  of 48,384,000, which only fits l/s and m3. `MaxVolume` is per `ReturnPeriodDays`
  or `consecDays`; a period of 0 means it was not recorded.
- Northland states units in its field aliases.

## Traps

- Canterbury's "Active" layers also hold applications and inactive consents.
  Only `Issued - Active` and `Issued - s124 Continuance` are returned.
- Waikato's layer mixes applications with authorisations.
- One consent can be drawn at many points. Identical rows for one consent are
  merged, and `points_in_range` gives the count.
- Expired consents can continue under section 124 while a renewal is decided,
  so a passed expiry date does not mean the take has stopped.
- Some bores show impossible rates, such as 791,723 l/s in Canterbury. The number
  is shown but not converted.
- Dates are stored as UTC midnight by some councils and NZ midnight by others.
- Northland's older `WAT_Water_Take_Consents` layer is a June 2022 run. It is not used.
- Bay of Plenty's status "No water allocated" means nothing has been allocated
  yet, not that none is available. The status text is not passed on.

## Privacy method

`scripts/layers.py` lists the fields requested and the words allowed through. A new
word from a council is left out until someone reviews it and adds it there.
`scripts/test_takes.py` puts a made-up holder name in every field and checks it
never appears. All its rows are made up.

## Terms

- Waikato: item licence "Creative Commons Attribution 4.0 International", with the
  note that the data "may be subject to Privacy regulations"
  (<https://www.arcgis.com/home/item.html?id=44a06f0cd28244edae0ded7eacb46e7c>).
- Bay of Plenty: item licence "CC BY-ND 4.0 ... If you remix, transform, or build
  upon the material, you may not distribute the modified material"
  (<https://www.arcgis.com/home/item.html?id=e1529f417ec44ddfbe8aba74b00110fd>).
- Canterbury: the council's open-data listing for these layers links to CC BY 3.0
  NZ (<http://creativecommons.org/licenses/by/3.0/nz/>). The website terms
  (<https://www.ecan.govt.nz/info/copyright>) are narrower.
- Northland: the items state no licence.
