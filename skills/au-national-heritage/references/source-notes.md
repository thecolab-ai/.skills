# Source notes

- Primary owner: Australian Government Department of the Environment
- Primary source: https://gis.environment.gov.au/gispubmap/rest/services/ogc_services/National_Heritage_List/FeatureServer/0
- Data licence: Department of the Environment, 2016. No explicit licence in service metadata.
- Declared outbound hosts: gis.environment.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-27

The National_Heritage_List_Australia ArcGIS feature layer contains nominations
as well as registered places. Confidential locations may be generalised by
the department. Avoid inferring locations or presenting these records as a
complete list of applications. Excluded spatial records can include rejected,
ineligible, removed or destroyed places.

Read layer 0 with two GET queries. Compare returnIdsOnly with the non-spatial
attribute query on the same where=1=1 condition. Fail if the IDs differ or
a transfer limit is reached. The layer held 151 features for 144 place IDs
at verification, below its 10,000 row limit. PLACE_ID can span states and
separate polygons in one state. Skip malformed attributes by OBJECTID.
If valid features disagree on name,
class, status or register date, omit the conflicting place. Keep UPDATED
separately for each feature. Return distinct department HTTPS links from URL.
If the layer returns just the original eight fields, return an empty link list.
The department publishes no update interval here.

The fixture keeps selected public facts and field definitions, without
addresses, descriptions or map shapes. ArcGIS date fields use milliseconds
since the Unix epoch and all populated dates checked were midnight UTC.
