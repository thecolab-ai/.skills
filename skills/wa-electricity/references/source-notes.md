# Source notes

- Primary owner: Australian Energy Market Operator (AEMO)
- Primary source: https://data.wa.aemo.com.au/public/market-data/wemde/referenceTradingPrice/current/
- Data licence: AEMO copyright permissions with attribution
- Declared outbound hosts: data.wa.aemo.com.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

Use the one JSON file in the current directory. No paging. Require a matching
trading day and exactly 48 published prices in half-hour order. The CLI
rejects a trading day ending more than or exactly 24 hours ago and a day
still in progress. `meta.total`, `returned` and `complete` describe this file.
The link changes daily. Retrieval time is in UTC.

AEMO describes the reference trading price as the time-weighted average
of energy clearing prices in the trading interval in [section 2.7 of its WEM
API summary](https://www.aemo.com.au/-/media/files/electricity/wem/participant_information/guides-and-useful-information/summary-of-wem-api-endpoints.pdf).
The CLI uses that published field directly.

From this skill folder run `python3 scripts/test_contract.py` offline and
`python3 scripts/smoke_test.py` for one live lookup. `scripts/provenance.py`
builds the JSON envelopes.
