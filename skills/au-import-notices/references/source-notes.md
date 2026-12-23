# Import industry advice notices

- Authentication: none
- Last verified: 2026-12-23
- Source: https://www.agriculture.gov.au/biosecurity-trade/import/industry-advice

One request reads a complete annual table in published order. No individual
notice or external link is fetched. The source has no next page. Check
the annual heading, table schema, dated rows, first sequence number and
unique IDs before local filtering. The index is not always chronological.
`meta.latest_data` is the latest listed date in the index, `page_updated`
is the source timestamp with offset and retrieval time is UTC. Both are
independent of search filters. Current-year pages with no notice in 31
days fail as possibly stale. This is a local check. Prior years are archives.

The [2025](https://www.agriculture.gov.au/biosecurity-trade/import/industry-advice/2025)
and [2026](https://www.agriculture.gov.au/biosecurity-trade/import/industry-advice/2026)
fixtures retain selected rows and headings. © Department of Agriculture,
Fisheries and Forestry, 2025 and 2026, CC BY 4.0. Run
`python3 scripts/test_contract.py` offline and `python3 scripts/smoke_test.py`
for both fixtures and one live archive lookup. The JSON envelopes from
`scripts/provenance.py` report invalid or unmatched queries (2), missing
timezone data (3), blocks (4), network errors (5) or changed data (6).
