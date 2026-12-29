# Source notes

The City alerts “Water and sewerage outages” filter carries the content type
in the query. Further pages append `(pageindex=N)` to the same query. The CLI
checks the requested content type, page selection, total notices and repeated records before filtering.
A malformed notice counts towards the total and is reported separately.
Only an explicit empty message with the expected filters can confirm zero.
It reads at most ten pages. Listings may change during retrieval.

The dates belong to the notice. The CLI keeps the displayed window and reads
the start and end attributes for ISO times. The source states no overall
update time, so `scripts/provenance.py` leaves out `latest_data`.

Invalid input exits 2, blocked requests 4 (preserving Retry-After when supplied),
network failures 5 and unverified listings 6. A verified zero exits 0. No failure
establishes that there are no interruptions.

The offline checks in `scripts/test_contract.py` use trimmed page structure with
invented values. `scripts/smoke_test.py` runs them before checking the live listing.

- Source: https://www.goldcoast.qld.gov.au/Services/Emergencies-disasters-outages/City-alerts
- Authentication: none
- Last verified: 2026-12-23

Recycled water notices include affected customers and zones in the message when listed.
