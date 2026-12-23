# Source notes

- Primary owner: Hunter Water Corporation
- Primary source: https://api-waterstorage.hunterwater.com.au/api/samples
- Data licence: © Hunter Water Corporation. Attribution required, restrictions apply.
- Declared outbound hosts: api-waterstorage.hunterwater.com.au, waterstorage.hunterwater.com.au and www.hunterwater.com.au (last two are links only)
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The public [storage dashboard](https://waterstorage.hunterwater.com.au/)
uses the single JSON response at `/api/samples`. The app labels
`levelAmount` and `capacityAmount` in ML. `levelPercent` is already
a percentage. Report each published number as supplied. The dashboard's
history notes describe daily updates subject to quality checks and
connectivity, and a reduction to Grahamstown's operating level in 2024.
Percent full and the operating level have different meanings.

JSON uses `meta` and `results`. Each figure is from the same feed update,
including separately supplied comparison values. No additional pages were
advertised. The CLI checks the two dams, two sandbeds and publisher total
before filtering, compares volume sums to within 0.01 ML and checks
percentages to within 0.011 percentage points for rounding. A changed
roster, incomplete period or new paging field fails the whole request.
A local freshness check rejects timestamps over 48 hours old or more than
five minutes ahead. Retrieval time is separate from the feed update.

Exit codes are 2 for invalid input, 3 for missing zone data, 4 for blocks
or throttling, 5 for upstream failure and 6 for unusable data.

© Hunter Water Corporation. [Reuse conditions](https://www.hunterwater.com.au/copyright-and-disclaimer)
apply to source material. The fixture uses the observed structure with
invented volumes, percentages and date to avoid redistributing restricted
data. Run `scripts/test_contract.py` offline and `scripts/smoke_test.py`
for a single live request.
