# Source notes

- Primary owner: Australian Energy Market Operator (AEMO)
- Primary source: https://data.wa.aemo.com.au/public/market-data/wemde/operationalDemandWithdrawal/realTime/OperationalDemandAndWithdrawalEstimate.json
- Data licence: AEMO Material may be used for any purpose with accurate attribution to AEMO and the material.
- Declared outbound hosts: data.wa.aemo.com.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

Use either the realTime JSON or one [daily file](https://data.wa.aemo.com.au/public/market-data/wemde/operationalDemandWithdrawal/dailyFiles/).
Neither has paging. [AEMO's data update](https://www.aemo.com.au/-/media/files/market-it-systems/wem/2027/wem-market-data-site-july.pdf#page=5)
documents operational demand and withdrawal in MW. Daily dispatchInterval
starts and asAtTimeStamp ends are five minutes apart. Live estimates have
only asAtTimeStamp. Reject future readings. Flag estimates older than three minutes
in the reading type instead of presenting them as live.

The CLI verifies every timestamp from 08:00 until 08:00 next day before
selecting an interval. total counts the file before filtering, returned
counts matches and latest_data is the last as-at time in the file.
The contract repeats the first interval's MW over synthetic timestamps.
AEMO errors, warnings and unexpected notices fail closed.
