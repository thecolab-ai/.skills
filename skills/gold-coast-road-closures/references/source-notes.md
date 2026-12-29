# Source notes

- Primary owner: City of Gold Coast
- Primary source: https://services.arcgis.com/3vStCH7NDoBOZ5zn/arcgis/rest/services/Temporary_Road_Closure/FeatureServer/0
- Data licence: CC BY 3.0
- Declared outbound hosts: services.arcgis.com
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

Read layer dataLastEditDate before and after the query. Match each page
of up to 1000 features against the sorted ArcGIS object ID list. Reject
mismatches, a changed layer edit, or more than 10000 rows. Flag edits
older than seven days. The source does not promise a refresh interval.
After page IDs and schema agree, skip malformed sections individually.
Counts of missing locations cover the readable sections only.

Read UTC epoch milliseconds as Queensland calendar dates. Operating
hours come from a separate text field. Flag source dates outside
1000000000000 to 4102444799999 milliseconds as suspect and withhold them.
For example two Jefferson Lane sections had start years of 0202.
Four records from two pages illustrate missing fields, a suspect date
and a future closure at verification. Field metadata trimmed.

The ArcGIS service returned HTTP 403 for robots.txt even though the public layer was readable.
