# Source notes

- Primary owner: Brisbane City Council
- Primary source: https://data.brisbane.qld.gov.au/explore/dataset/parking-clearways/information/
- Data licence: CC BY 4.0
- Declared outbound hosts: data.brisbane.qld.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

Read [dataset metadata](https://data.brisbane.qld.gov.au/api/explore/v2.1/catalog/datasets/parking-clearways)
and the unpaginated /exports/json projection with limit=-1. Verify records_count
before spatial filtering. latest_data is data_processed. The catalogue gives no
update frequency. This skill warns about processing dates over 30 days old and rejects
future dates. Processing does not establish when signs were surveyed.

Check every segment of each LineString or MultiLineString, including the
boundary. Exclude the separately labelled loading zone. Skip duplicate IDs,
bad geometries and unexpected categories with a partial flag. Nulls and
explicitly unavailable hours remain unknown. The fixture trims a council
export and adjusts records_count to match, under the same CC BY 4.0 licence.

Machine errors contain empty results and an error with the exit code.
2 means invalid input, 4 blocked or rate limited, 5 retrieval failure and
6 incomplete or changed source data.

Brisbane City Council’s data portal disallows automated access to /api/ in robots.txt, including these requests. Check permission before use.
