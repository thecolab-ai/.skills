# Source notes

- Primary owner: Northern Territory Department of Logistics and Infrastructure
- Primary source: https://dli.nt.gov.au/data-feeds/bus-gtfs/google-transit-darwin.zip
- Data licence: Creative Commons Attribution
- Declared outbound hosts: dli.nt.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

The [Alice Springs ZIP](https://dli.nt.gov.au/data-feeds/bus-gtfs/google-transit-alice.zip)
uses the same tables as Darwin. `latest_data` is the minimum start and maximum
end in calendar.txt, not a publication timestamp or assurance of continuous
service. Each area is checked separately. Reject expired feeds. Apply
calendar_dates.txt additions and removals after weekly flags, skip pickup
type 1 and exclude each trip's highest stop sequence even when pickup is 0.
Timepoint 0 means approximate. Pickup types 2 and 3 require contacting the
operator or driver respectively. Archives are not paged.

Code 2 covers unmatched queries, dates outside coverage and no matching
departures. Codes 4 and 5 indicate a block or unavailable service. Code 6
indicates invalid or stale data. Run `scripts/test_contract.py` offline and
`scripts/smoke_test.py` for fixture and live checks with Python 3.
