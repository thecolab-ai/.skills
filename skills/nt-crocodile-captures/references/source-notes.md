# Source notes

- Primary owner: Parks and Wildlife Commission of the Northern Territory
- Primary source: https://data.nt.gov.au/dataset/nt-crocodile-capture-zones-and-daily-count
- Data licence: CC BY 4.0
- Declared outbound hosts: data.nt.gov.au, ftp-dlrm.nt.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

Follow the public ZIP download on the dataset page. The portal disallows API crawling and requests a ten-second crawl delay. Space queries accordingly. The download host returned 404 for robots.txt. See the [metadata and attribution terms](https://www.ntlis.nt.gov.au/metadata/export_data?type=html&metadata_id=C67DB1A044D43F3BE0532144CD9B0761).

Use the XLSX archive member date (zone unspecified) for export freshness, independent of the portal listing update. Reject future exports and warn on exports older than 14 days. Read the Daily capture sheet by cell reference. Count one row per capture, verifying sequential OBJECTID, Excel dates and shared strings for species and nonblank areas. Skip a record with its sheet row if a required capture field is malformed. A damaged method alone leaves the capture in the count and flags its sheet row separately. Only the published broad region and zone are used.

The Year total tab in the 23 December 2026 export ended in 2025 and had a cached 2025 total of zero despite daily entries. These queries aggregate the daily records for both species independently. Do not equate them to the saltwater map.

Run scripts/test_contract.py offline and scripts/smoke_test.py live. No matches exit 0 on a complete file and 6 if unreadable rows could match. Exit 2 means invalid input, 4 blocked or rate limited, 5 fetch failure, 6 changed or unverifiable data.
