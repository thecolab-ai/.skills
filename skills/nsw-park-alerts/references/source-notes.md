# Source notes

- Primary owner: NSW National Parks and Wildlife Service
- Primary source: https://www.nationalparks.nsw.gov.au/alerts/alerts-list
- Data licence: CC BY 4.0 with exceptions, personal non-commercial use only
- Declared outbound hosts: www.nationalparks.nsw.gov.au, api-prd.nswparks.cloud
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The public page sets data-alerts-url for its list. Read that single JSON
snapshot and check its AlertTypes counts, unique IDs and fields before
filtering. The header counter is a separate request and can differ.
The LocationAlerts lookup omitted some IDs at verification, so the CLI
searches the notice text directly. Markdown link targets are excluded from
matching. Relative links resolve against https://www.nationalparks.nsw.gov.au/.

In scripts/provenance.py output, latest_data is the greatest LastModifiedDate
in the list. There is no snapshot timestamp. A newest edit more than one
calendar day from the UTC date fails closed, even on quiet days. Recent
edits cannot guarantee all notices are current. paging_complete covers
only this snapshot. total_matches precedes the limit.

Exit 2 means invalid input or no match. Blocks exit 4, network failures 5
and unusable snapshots 6. Run scripts/test_contract.py offline and
scripts/smoke_test.py for fixture checks and one live lookup. Fixtures use
trimmed public facts with simplified text and adjusted counts.
