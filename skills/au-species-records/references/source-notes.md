# Source notes

- Primary owner: Atlas of Living Australia
- Primary source: https://biocache-ws.ala.org.au/ws/occurrences/search
- Data licence: Varies by dataset
- Declared outbound hosts: biocache-ws.ala.org.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The public biocache search returns summaries with pageSize=0. One GET
asks for state, scientific name, dataset and licence facets with up to 500
buckets each. Incomplete sums, changed filters or unexpected names fail
closed. Counts are by record rather than individual. No spatial fields
are requested. The year is taken directly from the Atlas event index
without converting local dates or inferring observation times.

The fixture trims a 1900 search for Phascolarctos cinereus to aggregate
facts, credited to NSW BioNet Atlas, Victorian Biodiversity Atlas and
WildNet - Queensland Wildlife Data via Atlas of Living Australia, under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

Run scripts/test_contract.py offline and scripts/smoke_test.py for fixture
checks and one aggregate request. scripts/provenance.py formats JSON.
Exit 2 covers invalid filters and no matches, 4 blocked requests or rate
limits, 5 network failures and 6 changed or incomplete responses.
