# Far North District Council map

- Primary source: https://services5.arcgis.com/H4FlrMy6xTBd6Ywx/arcgis/rest/services/DistrictFacilities_FNDC_public/FeatureServer/0
- Authentication: none
- Last verified: 2026-12-27
- Declared outbound host: services5.arcgis.com
- Data and trimmed sample © Far North District Council, [District Facilities (FNDC) - PUBLIC](https://www.arcgis.com/home/item.html?id=45435b258c0f43cf8f8eb83385595e9f), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The sample selects two records and fields, with geometry requested in WGS84.

The [maritime page](https://www.fndc.govt.nz/Facilities/Maritime-Facilities-in-the-Far-North)
links to a [map](https://www.arcgis.com/home/item.html?id=8e654357a7d44b0b96280574529ac638)
that filters this layer to Public boat ramps and wharves or jetties. The layer
also supplies parks, toilets and other categories. At verification the eight
selected categories held 277 public points including an unnamed park. Preserve
null labels, repeated names and distinct object IDs. Location can be a short
note instead of an address. Individual edit times were missing.

Read layer metadata, query public IDs for the selected categories, then read
the same points ordered by OBJECTID in up to ten pages of 1,000. Reject
incomplete lists and records contradicting the public category filter,
even if the record ID is unreadable. A missing subtype is returned as null.
Skip isolated invalid positions and report the IDs, including unmatched
index IDs for malformed features on full pages. Report categories without
mapped entries only after a complete read. All search terms
stay local. Failure codes cover bad input or no match (2), access refusal
(4), outage (5) and invalid or incomplete data (6).

Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for a live check.

The ArcGIS layer host returned HTTP 403 for robots.txt, so its crawler rules could not be verified.
