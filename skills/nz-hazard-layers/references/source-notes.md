# Source notes

- Primary owner: NEMA, GNS Science and New Zealand councils
- Primary source: https://services5.arcgis.com/cJn6oR1QqErYBL5d/arcgis/rest/services/Aotearoa_Tsunami_Evac_Zones/FeatureServer/117
- Every other layer, with its URL, licence and fields: `scripts/layers.py`
- Declared outbound hosts: services5.arcgis.com, services.arcgis.com, services1.arcgis.com,
  services2.arcgis.com, services6.arcgis.com, services7.arcgis.com, gis.gns.cri.nz,
  mapping.gw.govt.nz, gis.ccc.govt.nz, gis1.ecan.govt.nz, maps.es.govt.nz
- Authentication: none
- Last verified: 2026-12-22
- robots.txt: the council, GNS and ArcGIS hosts publish none that limits these paths

## How a point is checked

1. Stats NZ regional council and territorial authority boundaries 2025 (CC BY 4.0)
   give the region and district. If that fails, the command fails.
2. Each layer's own metadata is read first. If the layer name has changed, the layer
   is refused. ArcGIS layer numbers get reused, so a number alone is not proof.
3. The point is matched against polygons, asking for named fields only.
4. A layer that fails goes in `could_not_check` and sets `partial`. After one failure
   a server is not asked again in that run.

`date` is the layer's last data edit when the service publishes one. Otherwise it is
the year of the study, or "not stated by the publisher". An edit date is not the date
the hazard was modelled.

## When a blank map counts as "not mapped here"

Only with evidence that the map covers the point:

| Map | Evidence |
| --- | --- |
| Tsunami | an Inland or Safe polygon covers the point |
| Fault traces | GNS says AF250 covers the mainland; its coverage layer marks the point as land |
| Fault zones | the GNS coverage layer says "High-res available" at the point |
| Christchurch flood | inside Christchurch City and outside the council's "No Flood Model" polygons |
| Horizons flood | inside the "Limit Of Model Extent" layer |
| Wellington liquefaction | the layer description says it covers "the entire region" |

Every other blank answer is "no map found".

## Traps

- **Tsunami zones overlap.** One Petone point returns both "Inland, you do not need to
  evacuate" and "ORANGE". The evacuation zone wins, and the contradicting entry is
  left out and named in `reason`.
- **"Inland" is not always outside.** In Nelson-Tasman it carries the text "zones are
  not yet defined", so the text is checked before the zone name.
- **GNS coverage layer 9** ("No High Res Data") also holds polygons labelled "High-res
  available". A hit alone does not mean a gap; the label does. In a sample of 60 fault
  zones, all sat under "High-res available".
- **Christchurch's unmodelled polygons stop at the city boundary**, so a point in
  Timaru is outside them too. The layer is used for Christchurch City only.
- **Waikato's `HAZ_LOCAL_SCALE_FLOOD_MOD_COV`** describes local river models, not the
  regional flood layer, so it is not used as coverage.
- **Hawke's Bay's open layer** held only Esk Valley models on 2026-12-22.
- **Southland layer 3 "Flooding"** is a group and cannot be queried; layer 7 is used.
- Environment Canterbury marks some 2012 eastern Canterbury rows `Superseded: Y`.

## Adding a map

Add a row to `scripts/layers.py` with the layer's exact name, the fields to return, the
licence text as the publisher states it, and `covers` only when there is evidence.
