# Community hubs

- Source: https://data.brisbane.qld.gov.au/explore/dataset/community-recycling-hub-locations/
- Composting: https://data.brisbane.qld.gov.au/explore/dataset/community-composting-hub-locations/
- Authentication: none
- Last verified: 2026-12-23

Read Explore v2.1 metadata and records for the selected directory.
Use last-updated-custom and update-due-custom. A later portal processing
date can reflect republication. Reject overdue directories, repeated IDs,
missing fields, invalid coordinates and disagreement among metadata,
total count and received page length. Fail if more than 100 records.

At verification, 52 recycling sites included three trial hubs and
four centres with links instead of items. There were 24 compost sites.
The two directories use different suburbs for Downfall Creek Bushland
Centre. No linked pages are fetched. The reduced fixture holds four
records from each directory, Brisbane City Council (CC BY 4.0).

Run scripts/test_contract.py offline and scripts/smoke_test.py for live
mobile phone listings. Invalid or unmatched filters exit 2, access refusals
4, network failures 5 and inconsistent or stale inventories 6.

Brisbane City Council’s data portal disallows automated access to /api/ in robots.txt, including these requests. Check permission before use.
