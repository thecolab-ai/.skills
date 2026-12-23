# Source notes

- Primary owner: Australian Competition and Consumer Commission
- Primary source: https://api.cdr.gov.au/cdr-register/v1/all/data-holders/brands/summary
- Data licence: Unknown; verify the source's reuse terms
- Declared outbound hosts: api.cdr.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The [CDR guide](https://www.cdr.gov.au/for-providers/how-find-data-holders-product-data-request-service)
explains public product data access. Read one of the following public lists.

- GET https://api.cdr.gov.au/cdr-register/v1/all/data-holders/brands/summary with x-v 2.
- GET https://api.cdr.gov.au/cdr-register/v1/all/data-recipients with x-v 4.

Each response is one array with empty meta and a self link. Check the
entire array before filtering and reject new paging or duplicate IDs.
Counts are observed rows only. The API supplies no independent total
or update schedule. Omit logos and third-party descriptions. The fixture
keeps selected public register fields and one example software product.

Exit 2 for invalid input or no match, 4 for blocks or rate limits, 5 for
unavailability and 6 for malformed responses. Never interpret absence
as evidence about a provider's accreditation.
