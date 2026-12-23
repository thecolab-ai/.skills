# DOC marine reserve map

- Authentication: none
- Last verified: 2026-12-23

[DOC's open data item](https://doc-deptconservation.opendata.arcgis.com/datasets/8c8b619c000f449dadb69d2103424bd1/explore) publishes the marine reserve view of NaPALIS. The [feature layer](https://services1.arcgis.com/3JjYDyG3oajxU6HO/arcgis/rest/services/DOC_Marine_Reserves_FHV/FeatureServer/0) includes records under the Marine Reserves Act 1971 and the Hauraki Gulf / Tīkapa Moana Marine Protection Act 2025. The older service without the FHV suffix is superseded and lacks extension records.

On 23 December 2026 the view held 51 records, including seven with no recorded area. These are counts of mapped records. One place can have several records. The skill reads the layer edit timestamp from `editingInfo.dataLastEditDate` and rejects future dates and edits more than 30 days old as a local freshness check. This does not date a legal change.

The server supplies counts, ordered attribute pages and optional WGS84 GeoJSON batches. The CLI checks counts and distinct identifiers and reconciles each polygon with its NaPALIS ID. Web requests use the public ArcGIS service, which returned HTTP 403 for robots.txt during verification. The data endpoint was accessible without authentication.

The fixture contains selected fields from two Cape Rodney records and trimmed layer metadata. Crown Copyright: Department of Conservation Te Papa Atawhai 2026, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Retrieved 23 December 2026 and potentially out of date.
