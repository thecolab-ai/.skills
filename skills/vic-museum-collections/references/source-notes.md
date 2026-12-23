# Source notes

- Primary owner: Museums Victoria
- Primary source: https://collections.museumsvictoria.com.au/developers
- Data licence: per record, generally CC BY 4.0 for text
- Declared outbound hosts: collections.museumsvictoria.com.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The public GET /api/search endpoint supports envelope=true. The CLI checks
the embedded status, totalResults, totalPages, link relations and row count
before returning a page. HTML emphasis is removed from display titles.
Only catalogue metadata is extracted. Dates are UTC. latest_data in the
scripts/provenance.py envelope is the newest modification on the page,
not a timestamp for the whole catalogue. Old records are valid.

Invalid input and no results exit 2, access blocks 4, network failures 5
and malformed results 6. Run scripts/test_contract.py offline and
scripts/smoke_test.py for fixture checks and a single live ID lookup.

Fixture from Museums Victoria records
[139139](https://collections.museumsvictoria.com.au/specimens/139139),
[269559](https://collections.museumsvictoria.com.au/items/269559) and
[17816](https://collections.museumsvictoria.com.au/articles/17816).
Trimmed to catalogue fields under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
