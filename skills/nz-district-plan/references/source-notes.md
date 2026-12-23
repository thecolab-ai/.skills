# Source notes

- Primary owner: New Zealand councils
- Primary source: https://unitaryplanmaps.aucklandcouncil.govt.nz/upviewer/ (one of eight; see the table)
- Declared outbound hosts: dp.hurunui.govt.nz, districtplan.ccc.govt.nz, districtplan.npdc.govt.nz, eplan.selwyn.govt.nz, eplan.taupodc.govt.nz, eplan.wellington.govt.nz, gis.wcc.govt.nz, services.arcgis.com, services1.arcgis.com, services2.arcgis.com, services6.arcgis.com, services7.arcgis.com, services9.arcgis.com, unitaryplanmaps.aucklandcouncil.govt.nz, waimakariri.isoplan.co.nz, www.ashburtondc.govt.nz, www.kaikoura.govt.nz, www.mackenzie.govt.nz, www.pncc.govt.nz, www.rotorualakescouncil.nz, www.timaru.govt.nz, www.waimatedc.govt.nz, www.waipadc.govt.nz, www.waitaki.govt.nz
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-22

The CLI only sends requests to `gis.wcc.govt.nz` and the `arcgis.com` hosts. The other hosts appear in links.

## Zone layers

| Area | Layer |
|---|---|
| Council boundaries (Stats NZ 2026) | https://services2.arcgis.com/vKb0s8tBIA3bdocZ/arcgis/rest/services/Territorial_Authority_2026/FeatureServer/0 |
| Auckland | https://services1.arcgis.com/n4yPwebTjJCmXB6W/arcgis/rest/services/Unitary_Plan_Base_Zone/FeatureServer/0 |
| Wellington | https://gis.wcc.govt.nz/arcgis/rest/services/2024DistrictPlan/2024DistrictPlan/MapServer/122 |
| New Plymouth | https://services2.arcgis.com/JthOmqz8HxPqljUO/arcgis/rest/services/OpenData_Strategy_DistrictPlan_PartOperative/FeatureServer/51 |
| Palmerston North | https://services.arcgis.com/Fv0Tvc98QEDvQyjL/arcgis/rest/services/DISTRICTPLAN_PlanningZones/FeatureServer/0 |
| Taupō | https://services7.arcgis.com/S7DHOirgbYgdtrbR/arcgis/rest/services/Zone_NPS_view/FeatureServer/0 |
| Rotorua | https://services6.arcgis.com/NIWVPpy3nWPIOE2J/arcgis/rest/services/Zoning/FeatureServer/0 |
| Waipā | https://services9.arcgis.com/OsxSXqmTWVTZQ9ie/arcgis/rest/services/WaipaDistrictPlan_Zones/FeatureServer/0 |
| Canterbury | https://services1.arcgis.com/RNxkQaMWQcgbiF98/arcgis/rest/services/Canterbury_Operational_District_Plan_Zones_(View)/FeatureServer/0 |

Overlay layers are listed in `scripts/plans.py`. `meta.latest_data` is the date the council last edited the zone layer. It isn't the date the plan took effect.

## Plan status evidence (22 December 2026)

- **Auckland, Wellington, Taupō:** each zone record has a status. Auckland's 139,486 records were operative except 12 proposed and 4 subject to appeal.
- **Selwyn:** the council says decisions on its proposed plan were notified on 19 August 2023, and that the previous plan still applies only in areas under appeal: https://www.selwyn.govt.nz/property-And-building/planning/selwyn-district-plan/partially-operative-district-plan
- **Waimakariri:** the council adopted decisions on 24 June 2025. Rules not under appeal are treated as operative, and the matching 2005 rules no longer apply: https://www.waimakariri.govt.nz/planning/district-plan
- **Timaru:** decisions were notified on 19 March 2026 and appeals are before the Environment Court: https://www.timaru.govt.nz/services/planning/district-plan/proposed-district-plan
- For all three, the Canterbury layer's zone names are the earlier plan's, such as `Living 1` and `Res1`.
- **Mackenzie:** the council is replacing its plan in stages. **Waitaki:** submissions on a proposed plan closed on 16 May 2025.
- **Palmerston North:** the layer has no status. The council lists proposed plan changes on its district plan page.

Recheck these when updating the skill, because plan status changes with each decision and appeal.

## Traps

- ArcGIS reports its own errors with HTTP 200, so the CLI checks each answer for an `error` object.
- Auckland stores zones, status and overlay types as numbers. The CLI decodes them with the layer's own list and stops on a code the list doesn't explain.
- Auckland's `Hauraki Gulf Islands` zone means the Unitary Plan doesn't zone that land.
- Several layers hold staff emails, appellants' names, site addresses or notes about sensitive Māori sites. Only the fields named in `plans.py` are requested. Wellington's map service returns every field, so the CLI drops the rest. New Plymouth sites of significance to Māori and archaeological sites return only a site number.
- New Plymouth's combined overlay query is too long for a web address, so it is sent in the request body. It is still a read.
- Layer 45 in the New Plymouth service returned "Invalid query parameters" for every location query, though a plain listing worked. It is queried separately so that it can't fail the others.
