# Source notes

Authentication: none

Last verified: 2026-12-22

## Soil drainage

- Dataset page: https://datastore.landcareresearch.co.nz/dataset/nzenvds, New
  Zealand Environmental Data Stack v1.1, licence "CC-BY 4.0 (Attribution)".
- The layer is one file, `soil_drainage.tif`, inside a 4.4 GB ZIP last modified
  on 6 April 2022. The skill reads that file's bytes by HTTP range, then checks its
  name, size and CRC-32. If the archive changes, the command fails and the
  position in `scripts/cli.py` must be found again.
- The host's robots.txt disallows `/api/` and asks for 10 seconds between
  requests. The download path is allowed. Keeping one local copy means one
  request per machine.
- Grid: 100 m, EPSG:2193, 10,217 x 14,931 cells, 32-bit, LZW, NaN for no data.
- The publisher's copy of the
  [layer record](https://lris.scinfo.org.nz/layer/107284-nzenvds-soil-drainage-capacity-v10/)
  says: five classes ranging from "very poor" (1) to "good" (well drained, 5),
  generated as part of LENZ (Leathwick et al. 2002). It does not define 0. Zeros turn
  up on riverbeds, so they are reported as unknown.
- Cite McCarthy et al., https://newzealandecology.org/nzje/3440/

## Land use

- Service: `https://arcgis.mfe.govt.nz/server1/rest/services/Unrestricted/MfE_LUCAS_LUM_NZ_Mainland_2020_v005_feature/FeatureServer/0`
- Record and licence (CC BY 4.0): https://data.mfe.govt.nz/layer/117733-lucas-nz-land-use-map-2020-v005/
- Fields read: `LUCID_2020`, `SUBID_2020`, `LUCID_1989`, `SUBID_1989`. Values look
  like `75 - Grassland - High producing`. No others are requested.
- The record gives dates "nominally at" 31 December 1989 and 2020. It states no
  mapping scale. The ministry's guide to earlier LUCAS maps gives a 1 ha
  minimum area and 30 m minimum width; that was not confirmed for 2020.

## Rivers

- Service: `https://services.arcgis.com/xdsHIIxuCWByZiCB/arcgis/rest/services/LINZ_NZ_River_Name_Lines_Pilot/FeatureServer/0`
- Record and licence (CC BY 4.0): https://data.linz.govt.nz/layer/103632-nz-river-name-lines-pilot/
- LINZ calls the names and extents "an approximation" that "should not be taken as
  official", and says the pilot is unlikely to be updated.
- `feat_type` is `river_cl`, `canal_cl` or `drain_cl`. Named creeks can be typed
  as drains, so the nearest named waterway may be any type; its type is shown.
- Lines are fetched for a square around the point, then anything beyond the
  radius is dropped. A cut-short answer (`exceededTransferLimit`) is an error.

## Checked points

| Point | Drainage | Land use 2020 | Nearest river |
|---|---|---|---|
| 173.92, -35.98 | 2 | High producing grassland, dairy | unnamed, 167 m |
| 175.42, -37.97 | 1 | High producing grassland, dairy | unnamed, 131 m |
| 176.65, -39.98 | unknown (0) | Low producing grassland, ungrazed | Mangatarata Stream, 215 m |
| 171.76, -43.94 | 5 | Open water | Carters Creek, 611 m |
| 168.44, -46.16 | 5 | High producing grassland, non-dairy | unnamed, 1,091 m |
