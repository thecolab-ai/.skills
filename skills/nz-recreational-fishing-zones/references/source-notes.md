# Source notes

- Primary owner: Department of Conservation
- Primary source: https://services1.arcgis.com/3JjYDyG3oajxU6HO/arcgis/rest/services/DOC_HaurakiGulf_TikapaMoana_MarineProtectionAct_HFV/FeatureServer/0
- Data licence: CC BY 4.0 (DOC, © Crown). Motiti records: CC BY-ND 4.0, Bay of Plenty Regional Council
- Declared outbound hosts: services1.arcgis.com, www.doc.govt.nz, www.boprc.govt.nz (only the first is ever requested, the rest appear in answers as links)
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-30

## Hauraki Gulf (DOC)

Item https://www.arcgis.com/home/item.html?id=df4286efc6594011877076644d317011, "Other DOC Marine
Protections". The published layer is already filtered to sections 16 (seafloor protection areas) and
20 (high protection areas) of the 2025 Act. 17 records on 30 December 2026: 5 seafloor and 12 high,
all starting 25 October 2025 with no end date. `Start_Date` is midnight New Zealand time in UTC
milliseconds. DOC records no area figure, so none is reported.

## Motiti (Bay of Plenty Regional Council)

https://services1.arcgis.com/TWsoAGve3wb3oFHK/arcgis/rest/services/Regional_Coastal_Environment_Plan_Operative/FeatureServer

Item https://www.arcgis.com/home/item.html?id=e0bdc01f33064784a16998f66060206d. Layer 128 holds the
three areas and layer 129 their 18 corner points, both headed "Operative 11 Aug 2021". Point IDs are
text and arrive out of order, so the skill sorts them as numbers. The licence is CC BY-ND 4.0.

## Rules pages, linked and not fetched

- https://www.doc.govt.nz/parks-and-recreation/places-to-go/auckland/hauraki-gulf-marine-park/hauraki-gulf-marine-protected-areas/what-you-can-and-cant-do/
- https://www.boprc.govt.nz/environment/coast-and-ocean/motiti-protection-area/

Before an empty answer, the skill counts each layer's records, so a layer that was emptied is an
error or a named gap. If a source fails, matches from other maps carry `partial: true`.
Without matches the command fails.

## Errors and output

Exit 2 is a bad argument, 4 blocked or rate limited, 5 source unavailable, 6 changed source.
With `--json` an error is one object with `error.code`, `error.type` and `error.message`, and
`error.retry_after` when the service names a wait. `scripts/arcgis.py` holds the layer reader,
`scripts/provenance.py` the envelopes, `scripts/fake_arcgis.py` the offline stand-in for tests.

The service's `robots.txt` answered HTTP 403 "Invalid URL" and the queries answered without a key.
[Esri's terms](https://www.esri.com/en-us/legal/terms/web-site-service) bar systematic harvesting,
so keep to the lookups a person asked for.
