# Source notes

- Primary owner: NSW Department of Education
- Primary source: https://data.nsw.gov.au/data/dataset/nsw-education-nsw-public-schools-master-dataset
- Data licence: CC BY 4.0 (NSW Department of Education fields)
- Declared outbound hosts: data.nsw.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

Read the [CKAN metadata](https://data.nsw.gov.au/data/api/3/action/package_show?id=78c10ea3-8d04-4c9c-b255-bbf8547e37e7)
and the [master CSV](https://data.nsw.gov.au/data/dataset/78c10ea3-8d04-4c9c-b255-bbf8547e37e7/resource/3e6d5f6a-055c-440d-a690-fc0537c31095/download/master_dataset.csv).
The two requests use fixed URLs. A changed byte count can mean a refresh
or an incomplete download. Reject it, conflicting dates, duplicate codes
and extracts older than 180 days. This is a local freshness limit.

The download has no pages. The command trims field edges before matching.
`directory_records` counts all checked rows and `total` counts all matches.
An absent match exits 2, missing Sydney zone data 3, blocked requests 4,
network failures 5 and invalid source data 6.

The fixture contains three rows from the NSW Department of Education
2 October 2026 CSV, with unrelated fields removed, under CC BY 4.0.
Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` to check a
live postcode after checking the fixture.
