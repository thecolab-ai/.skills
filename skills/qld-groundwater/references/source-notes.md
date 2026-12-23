# Monitoring bore and report sources

- Authentication: none
- Last verified: 2026-12-23
- Layer: https://spatial-gis.information.qld.gov.au/arcgis/rest/services/InlandWaters/GroundAndSurfaceWaterMonitoring/MapServer/3
- Report: https://resources.information.qld.gov.au/groundwater/reports/waterleveldata?rn=42230934

Count the same ArcGIS bounding box before querying one page. Require WGS84
points inside it and check the returned length and transfer limit. Decode
drilling dates from ArcGIS epoch milliseconds as UTC dates. Each map link
must match the fixed report host, path and RN. No arbitrary URL is fetched.

The report is a CSV with a trailing empty column. Scan every row, including
older dates and records without a time. Compare day/month/year dates per
pipe. The newest date across pipes is in meta.latest_data. The CSV has no
published row count to compare against. A missing terminal newline or a
report over 2 MB fails. A confirmed last record in the file cannot establish
that later readings exist or have been uploaded.

The spatial host lists its sitemap. The report host rejected the robots.txt
request, so its crawler policy is unknown. Fixtures retain the trimmed
response layouts with invented data and no collector information.
Run `python3 scripts/test_contract.py` offline and `python3 scripts/smoke_test.py`
live. Errors use scripts/provenance.py. Exit 2 covers invalid input or an
empty map page, 4 blocked requests, 5 fetch failures and 6 unusable data.
