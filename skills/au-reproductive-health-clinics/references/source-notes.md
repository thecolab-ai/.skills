# Source notes

- Primary owner: Australian Government Department of Health, Disability and Ageing
- Primary source: https://services5.arcgis.com/OvOcYIrJnM97ABBA/arcgis/rest/services/Perinatal_Mental_Health_Centres/FeatureServer/0
- Data licence: CC BY 4.0
- Declared outbound hosts: services5.arcgis.com, www.arcgis.com
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-27

The two health.gov.au pages link to ArcGIS maps. Read public item metadata
and layer 0 of each backing service. The second layer is
https://services5.arcgis.com/OvOcYIrJnM97ABBA/arcgis/rest/services/Endometriosis_and_Pelvic_Pain_Clinics/FeatureServer/0.
Check the item ID, URL, public access and licence. Use the perinatal publication
month or pelvic pain "as at" month in the item snippet for latest_data.
No fixed cadence assumed. Flag months six or more calendar months behind UTC.

Compare the complete OBJECTID query with a single attributes page without
geometry. Reject pagination, short pages, duplicate or unexpected IDs and missing required columns.
Isolated invalid listings are named in skipped, using unmatched index IDs
for unreadable records on a full page. Partner comes from the perinatal layer.
PHN_NAME23, PHN_CODE23, Postcode and Website come from the pelvic layer.
Missing or malformed partner, PHN or postcode fields cause a partial warning.
Keep readable listings and treat an unmatched text search as inconclusive.
Operational_Status and Category supply the published labels respectively.
Shorten state names to abbreviations.
Keep the source's locality separately even if it differs from the street suburb.
The fixture trims both public feeds and their corresponding ID sets.

On 27 December 2026 the [Department's table](https://www.health.gov.au/our-work/endometriosis-and-pelvic-pain-clinics)
and June map both listed 33 clinics. For Norman Gardens the table's PHN name
ended in Rockhampton and the map's PHN306 name ended in Sunshine Coast.
Quote the map label with its month and flag the difference if relevant.
The map preserves the leading zero in 0810 for Coconut Grove.

The ArcGIS layer host returned HTTP 403 for robots.txt, so its crawler rules could not be verified.
