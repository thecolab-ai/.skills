# Source notes

- Primary owner: Christchurch City Council and Wellington City Council
- Primary source: https://gis.ccc.govt.nz/server/rest/services/OpenData/Tree/FeatureServer/0
- Data licence: CC BY 4.0
- Declared outbound hosts: gis.ccc.govt.nz, gis.wcc.govt.nz, www.arcgis.com, data-wcc.opendata.arcgis.com
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-30

`www.arcgis.com` and `data-wcc.opendata.arcgis.com` hold the dataset pages and are
only linked to. Neither council publishes a robots.txt for its map server (404).

Licences: Christchurch's open data feed gives CC BY 4.0 for the Tree layer.
Wellington's portal settings
(<https://www.arcgis.com/sharing/rest/content/items/2ab83a357e1a45fdb72f703338abfebd/data?f=json>)
say that its online GIS data is CC BY 4.0.

| | Christchurch `Tree` | Wellington `Parks/53` |
|---|---|---|
| Records, 30 December 2026 | 186,695 | 13,936 |
| Hidden by default | 49,249 `Removed`, 2,710 `Stump` | no such label |
| Newest date | 30 December 2026 (edit) | 1 July 2024 (visit) |
| No street or park name | 5,754 | 435 |
| No visit date | 11,106 | 10,172 |
| Species field | `Species` | `botanical_name`, or `botanical_name_other` |
| `tree_id` | `TreeID` | `OBJECTID`, which can change |

- Internal notes, photos, maintenance text and full addresses are not requested.
- Christchurch tree 135333 has an observation dated 3014. Future dates are given as
  null and listed in `source_errors`. A height of 0 is kept as published.
- Wellington spells some streets wrongly, such as `Lambton Que`. Other sites that
  share a word are listed in `other_sites_with_that_word`.
- Street names are checked against each council's address layer: Christchurch
  `OpenData/Property/FeatureServer/3`, Wellington `PropertyAndBoundaries/Address`
  (LINZ addresses). They also answer `--address`.
- Christchurch's layer holds some trees twice, word for word. The copies are merged
  and counted in `repeated_records_merged`. For a species alone, `total_matching` is
  the source's own count and still includes them.
- For a street or place the tool lists the IDs first and checks that each arrives. A
  large park such as Hagley Park South (3,908 records) needs several requests.
- A species alone is paged at the source and can match up to 60 published names.

Exit codes: 2 input, 4 blocked, 5 unavailable, 6 changed or unusable reply.
