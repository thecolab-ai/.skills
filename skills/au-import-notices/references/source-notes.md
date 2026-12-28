# Import industry advice notices

- Authentication: none
- Last verified: 2026-12-27
- Source: https://www.agriculture.gov.au/biosecurity-trade/import/industry-advice

Each annual table takes one request, with a second only for the January
fallback described in SKILL.md. No individual
notice or external link is fetched. The source has no next page. Check
the annual heading and table schema before local filtering. The linked
2021 through 2024 tables also use this layout. Normalise non-breaking
hyphens in numbers and retain printed dates, including dates with an
omitted year. Withhold unparseable dates rather than guessing the day. Sequence
gaps include a missing first number. Only links matching the DAFF host
and notice path are returned. The index is not always chronological.
`meta.latest_data` is the latest listed date within the archive year, `page_updated`
is the source timestamp with offset and retrieval time is UTC. Both are
independent of search filters. Current-year pages with no notice in 31
days carry a warning. This is a local check. Prior years are archives.

The [2025](https://www.agriculture.gov.au/biosecurity-trade/import/industry-advice/2025)
and [2026](https://www.agriculture.gov.au/biosecurity-trade/import/industry-advice/2026)
fixtures retain selected rows and headings. © Department of Agriculture,
Fisheries and Forestry, 2025 and 2026, CC BY 4.0. Run
`python3 scripts/test_contract.py` offline and `python3 scripts/smoke_test.py`
for both fixtures and one live archive lookup. The JSON envelopes from
`scripts/provenance.py` report invalid queries or unmatched filters in populated tables (2), missing
timezone data (3), blocks (4), network errors (5) or changed data (6).

If a filter finds no match and any records were skipped, the command exits 6.
An unmatched filter in a readable index exits 2. A complete header-only current index in January with matching update dates exits 0. No notices are listed and requirements remain unknown. Other empty annual tables exit 6.
