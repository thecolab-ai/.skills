# Annual guides

Each request reads one public HTML page from www.fairwork.gov.au. No key,
browser session or cache is required. Fair Work can revise the list during
the year. Retrieval time in UTC is separate from the page update date.

The parser checks the requested year, all eight headings, list boundaries,
weekday agreement and January to December coverage. The site gives no row
total to verify individual omissions. An unrecognised format fails with exit
6. Invalid inputs exit 2, access blocks 4 and network failures 5.

The fixture uses bare calendar facts from the 2027 guide in minimal markup.
Other entries for the offline tests are synthetic. No guide prose is bundled.
Run scripts/test_contract.py offline or scripts/smoke_test.py for fixture
checks followed by one live request. scripts/provenance.py formats responses.

- Primary source: https://www.fairwork.gov.au/employment-conditions/public-holidays
- Authentication: none
- Last verified: 2026-12-23
- The creativecommons.org licence link is printed for attribution only.
