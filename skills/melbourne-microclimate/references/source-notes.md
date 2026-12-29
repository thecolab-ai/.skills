# Source notes

- Primary owner: City of Melbourne
- Primary source: https://data.melbourne.vic.gov.au/explore/dataset/microclimate-sensors-data/
- Data licence: CC BY 4.0
- Declared outbound hosts: data.melbourne.vic.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

Use the City's [data dictionary](https://data.melbourne.vic.gov.au/api/explore/v2.1/catalog/datasets/microclimate-sensors-data/attachments/microclimatedata_metadata_attachment_datadictionary_docx)
for measurement units and ranges. Temperature uses the extended range.
The City's 15-minute cadence describes updates. Sampling may vary.

The Explore v2.1 records API groups by device for max(received_at).
Grouped total_count can describe just the page, so reject a full page.
A dataset with no devices at all is refused as a broken source.
Cap the directory at 30 devices to keep the second request small.
Fetch the exact device and UTC timestamp pairs and verify each is present.
The source can publish multiple distinct observations at the same timestamp.
Keep those readings together and report the device ID in `tied_latest_devices`.
Repeated identical rows are rejected. This preserves stale devices and null
fields. A new measurement arriving between requests belongs to the next
lookup. No authentication.

The fixture trims both 23 December 2026 responses to three devices and
adjusts the counts. [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

City of Melbourne robots.txt disallows /api/ including these requests. Check permission before use.
