# Source notes

- Primary owner: CitiPower and Powercor Australia
- Primary source: https://s3-ap-southeast-2.amazonaws.com/cppc-outage/outages.json
- Data licence: Copyright CitiPower and Powercor Australia. No open licence identified.
- Declared outbound hosts: s3-ap-southeast-2.amazonaws.com
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The operator's live outage list uses the public cppc-outage JSON object.
It groups ROWSET.ROW by ORDER_ID and adds CUSTOMERS across towns.
Keep each town and postcode with its own ETR and CREW_STATUS, since
these sometimes differ within an order. Exclude street descriptions and
map geometry. The only network request goes to the declared S3 host.
The map site allows crawling. A robots file was unavailable at the S3 host.

This file has no paging or independent count. total_orders and returned
count orders before and after local filtering. Reject unfamiliar wrappers,
repeated order/town/postcode triples, empty responses, future creation
times and files over 20 minutes old. This freshness threshold is a local
check. The source does not promise a refresh interval. Observed consecutive
snapshots were about a minute apart. The source uses Melbourne wall times.
Reject daylight saving gaps and ambiguous times. Unknown ETR and its
estimate_elapsed flag are null. Retrieval failures use error envelopes.

Run scripts/test_contract.py offline and scripts/smoke_test.py for one
live check. JSON metadata uses scripts/provenance.py.
