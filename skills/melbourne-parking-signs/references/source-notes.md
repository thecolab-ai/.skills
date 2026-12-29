# Parking inventories

- Source: https://data.melbourne.vic.gov.au/explore/dataset/sign-plates-located-in-each-parking-zone/
- Street links: https://data.melbourne.vic.gov.au/explore/dataset/parking-zones-linked-to-street-segments/
- Authentication: none
- Last verified: 2026-12-23

Read the two Explore v2.1 catalogue records and both complete JSON
exports. Verify each export length against records_count and warn about
processing dates over 365 days old as a client freshness check.
latest_data is the later processing timestamp. The exports can change
independently.

Join only at parkingzone level. Of 839 zones with street records, 218
had no sign records when checked. Zone 7500 had plates but no street.
Keep the lists separate so no plate is assigned to a specific segment.
The fixture retains four zones from City of Melbourne (CC BY 4.0).

Run scripts/test_contract.py offline and scripts/smoke_test.py for a
live zone. Invalid filters, or none matched in a populated inventory,
exit 2, access refusals 4, network failures 5 and inconsistent data 6.
If the inventory to search lists nothing, the result is empty with exit 0.

City of Melbourne robots.txt disallows /api/ including these requests. Check permission before use.
