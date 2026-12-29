# Source notes

- Primary owner: Australian Energy Market Operator (AEMO)
- Primary source: https://data.wa.aemo.com.au/public/market-data/wemde/facilityScada/current/
- Data licence: AEMO copyright permissions with attribution
- Declared outbound hosts: data.wa.aemo.com.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

[AEMO's market data update](https://www.aemo.com.au/-/media/files/market-it-systems/wem/2027/wem-market-data-site-july.pdf#page=5)
distinguishes Facility SCADA interval energy in MWh from the
end-of-interval SCADA series. Use the JSON publication under
facilityScada. Its dispatchInterval is the start of the five-minute
period. One current file, no paging.

Check the trading day in the filename and all timestamps. Require
a completed day. Warn if it ended at least 30 hours ago. Reject AEMO warnings, a missing or duplicate
interval or fewer than the 78 facilities observed on 22 December 2026.
Recheck the guard if the roster shrinks. No independent roster is supplied.
`total` counts facilities in the file, `complete` confirms interval
coverage within it and `latest_data` is the final period start.
`signed_mwh` is a decimal string to preserve source precision.

JSON uses `scripts/provenance.py`. The offline `scripts/test_contract.py`
extends three readings per facility with synthetic zeroes.
`scripts/smoke_test.py` checks the current live JSON.
