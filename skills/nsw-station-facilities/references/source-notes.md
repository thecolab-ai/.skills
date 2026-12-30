# Source notes

- Primary owner: Transport for NSW
- Primary source: https://opendata.transport.nsw.gov.au/data/dataset/25f006fd-d0fb-4a8e-bfda-7ea4033c1aeb/resource/e9d94351-f22d-46ea-b64d-10e7e238368a/download/locationfacilitydata.csv
- Data licence: Creative Commons Attribution 4.0
- Declared outbound hosts: opendata.transport.nsw.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

Use the [public CKAN record](https://opendata.transport.nsw.gov.au/data/api/3/action/package_show?id=public-transport-location-facilities-and-operators)
and the linked location facilities CSV. The resource is periodically
updated. The separate gateway API is deprecated. Do not use the authenticated
download API. The public dataset file was available directly without login.

The file has no paging and may end without a newline. Require an exact
resource byte count, expected columns and unique TSNs for
returned locations. Use the date portion of the resource's last_modified as
printed (no offset specified), with a 90-day caution against the UTC
calendar. Keep the published access wording and split pipe-separated items.
Keep MORNING_PEAK and AFTERNOON_PEAK as supplied, including differing
time formats. Leave out contact numbers and EFA IDs.

The fixture selects three records from the 17 December 2026 CSV with
phone fields cleared. Run scripts/test_contract.py for missing data,
changed records, geographic filters and host failures. The live smoke
check samples Central Station.

Unreadable short platform flags and absent accessibility or mode labels stay null. `meta.warnings` names affected locations and skipped rows, including duplicate TSNs.

Transport for NSW robots.txt excludes /search/ and /search? and permits the direct dataset requests used here.
