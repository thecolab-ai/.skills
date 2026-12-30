# Source notes

- Primary owner: NSW Department of Primary Industries and Regional Development
- Primary source: https://www.dpird.nsw.gov.au/fishing/closures/spearfishing-closures
- Data licence: State of NSW, CC BY 4.0 unless excluded.
- Declared outbound hosts: www.dpird.nsw.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

One request reads the published HTML. The dcterms.date year supplies
`meta.latest_data`. The revision date, effective dates and update schedule
are unknown. The parser rejects future years and warns on years before the previous
NSW calendar year. This local check does not confirm legal currency.

For example, the Wonboyn River section labels its map “Womboyn River”.
The Brunswick River map label also names Cape Byron Marine Park.
Search covers the displayed labels, excluding URLs and PDF contents.

The `scripts/provenance.py` envelopes use UTC retrieval times. Invalid
input or no match exits 2, missing time zone 3, blocks 4, network failures 5
and unreadable data or no verified match on a partial page 6.

The offline fixture retains four NSW schedule sections with a shortened
page wrapper. Run `python3 scripts/test_contract.py` offline and
`python3 scripts/smoke_test.py` to check the live schedule.

DPIRD robots.txt allows the fishing pages used here but excludes some research pages and administrative URLs.
