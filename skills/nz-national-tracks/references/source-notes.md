# National Tracks pilot

- Source: https://services2.arcgis.com/b5ADKIcWivL5vNaV/arcgis/rest/services/National_Tracks_Dataset_Pilot/FeatureServer/0
- Publisher: Herenga ā Nuku Aotearoa, Outdoor Access Commission
- Item and terms: https://www.arcgis.com/home/item.html?id=c67fa9a4ccae429faae8461bb5f5866e
- Authentication: none
- Last verified: 2026-12-27

The pilot combines government and third-party track data monthly. Read the ArcGIS layer's coded values for the seven labels and retain unmapped codes with a warning. Blank and null values return null. Warn on edits over 65 days old and reject future edits. Times are UTC. The segment ID identifies an object in this layer edition and may change after a refresh.

Read candidate IDs first. ArcGIS LIKE patterns include macron variants and allow gaps for punctuation. Check the normalised substring locally in each field to remove false matches. For 101–2,000 candidates, request names in one page before fetching full records. Reject duplicate IDs and read segments in batches of 25. No user-supplied SQL or wildcard operators. GeoJSON requests WGS84 and validates line geometry. No snapping, routing or inferred permissions. The test data retains one trimmed Milford Foreshore Walk segment and selected domain codes. Credit Herenga ā Nuku and the Department of Conservation (DOC Tracks), CC BY 4.0.

ArcGIS refused robots.txt with HTTP 403, so its crawler rules could not be verified.

If the expanded name search is too broad, a second ID query uses the supplied spelling with the same spatial filter. Only 1–100 literal matches proceed to full records. The warning identifies this narrower scope. Missing Description or ManagedBy fields in older rows are returned as null with a warning.

A verified map query with no records exits 0 on the first page. Map coverage remains unknown.
