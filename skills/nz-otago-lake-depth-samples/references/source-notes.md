# Source notes

- Primary owner: Otago Regional Council
- Primary source: https://envdata.orc.govt.nz/AQWebPortal
- Data licence: © Otago Regional Council. Personal, informational and not-for-profit use, with a prominent copyright acknowledgement
- Declared outbound hosts: envdata.orc.govt.nz, www.orc.govt.nz
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-30

## Endpoints

All under `https://envdata.orc.govt.nz/AQWebPortal`, no key.

| Request | Use |
|---|---|
| `POST /Data/Data_List` with `page=1&pageSize=5000` | all monitoring sites; 462 on 30 December 2026 |
| `GET /Data/DataSets?locationid=` | the series at one site, with first and last sample time |
| `GET /Export/DatasetCalculations?datasetId=` | unit numbers, called only for a measure the skill does not know |
| `POST /Export/BulkExportJsonFile` | the samples |

Lake depth sites are those named `Lake … EPI`, `Lake … HYP` or `Lake … 10m`: 29 sites on 30 December 2026.
Shore, jetty and level sites are left out.

## Measures

| Measure | Unit | Where |
|---|---|---|
| Nitrate nitrogen, ammoniacal nitrogen, dissolved reactive phosphorus | g/m³ (same as mg/L) | every site |
| pH | pH units | 10 m sites |
| E. coli | MPN/100 mL | one sample, Lake Hayes HYP, 13 December 2018 |

Most series start in 2016 or 2017. Lake Hayes starts in 2010, Lake Hawea South 10 m in 2000 and Lake Dunstan in 2019.

## Behaviour

- The portal answers with at most 20 series and silently drops the rest, and any name it does not know. The skill
  asks for 20 at a time and names any series that did not come back.
- All 9,073 values since 2010 were read on 30 December 2026. Every one had approval `Reflected` and grade `Unknown`, so the
  portal makes no stronger claim about quality. None had a qualifier. There is no "less than" marker.
- Three values are published as exactly 0, all on 24 May 2021. The answer notes them.
- An empty export means nothing has been released for that period, not that the lake was clean.
- The portal has no robots.txt (404).
