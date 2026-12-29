# Source notes

- Primary owner: AUSTRAC
- Primary source: https://online.apps.austrac.gov.au/rsr/
- Data licence: CC BY 4.0 with exceptions including third-party material
- Declared outbound hosts: online.apps.austrac.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-26

The public search pages query GET `remitters/` under `/rsr/` or `/vaspr/`.
The CLI uses their legal-name ordering, zero-based upstream page and
`vasprSearch` flag. It checks the echoed query, expected page length and
business number matches. The UI shows the conditions icon for a non-empty
conditions list. Neither null nor an empty list triggers it.

[AUSTRAC's search guide](https://www.austrac.gov.au/industry-and-business/austrac-online/austrac-online-guides-and-resources/austrac-online-user-guides/user-guide-register-us)
explains the search limit and qualifications on the accuracy of submitted
information. The fixture retains the response structure with invented
identifiers and names and removes addresses and internal IDs.

Invalid input, a page beyond the results exits 2. Access blocks
exit 4, unavailable service 5 and inconsistent responses 6. Treat errors
as unknown. No match cannot establish absence from the register.

A verified empty first search page exits 0 with an empty list and a caution about coverage.

The service can return a JSON FAILURE with code 403 inside HTTP 200,
including for some Unicode search terms. This is a block (exit 4).
Discard rows in any FAILURE response. A wrapped 5xx means the service is
unavailable (exit 5). Trim surrounding spaces before checking identifiers.
Keep original spelling in `meta.query` and check the echoed request against
`meta.search_term`. A labelled number must match the corresponding field.
Identical trading names within a record appear once in their original order.
