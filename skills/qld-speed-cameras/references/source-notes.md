# Source notes

- Primary owner: QLD Police
- Primary source: https://queensland.opendatasoft.com/explore/dataset/active-mobile-speed-camera-sites/
- Data licence: CC BY 4.0
- Declared outbound hosts: queensland.opendatasoft.com
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

Read the selected OpenDataSoft /api/explore/v2.1/catalog/datasets/
metadata and /exports/json. Compare the full export with records_count.
Require unique codes. Each fixture trims three records and adjusts counts.
The mobile snapshot uses site_number, primary_descriptor, site_status
and site_type. The trailer snapshot uses site_code, location_name and
status_description and provides no separate site type.

On 23 December 2026 these snapshots held 3606 mobile and 125 trailer
records. The Queensland Government [catalogue](https://www.data.qld.gov.au/dataset/active-mobile-speed-camera-sites)
says to ignore its last update date. Its separate DataStore copies had
different totals and trailer identifiers. Never merge them or claim a
current statewide count. Here latest_data is OpenDataSoft data_processed.
The 92-day warning is a client check based on the stated quarterly cadence.

Exit 2 covers no matches or invalid filters, 4 blocked or rate limited
requests, 5 network failures and 6 malformed or incomplete data.
