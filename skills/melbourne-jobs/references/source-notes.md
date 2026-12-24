# Source notes

- Primary owner: City of Melbourne
- Primary source: https://data.melbourne.vic.gov.au/explore/dataset/business-establishments-and-jobs-data-by-business-size-and-anzsic/
- Data licence: CC BY 4.0
- Declared outbound hosts: data.melbourne.vic.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

Both Explore v2.1 datasets publish annual groups by ANZSIC division and
business size. Use the census year as the observation date. The portal's
processing time refers to the whole dataset. Check the full JSON export
against the corresponding records endpoint's total_count for that year
before local filtering. The export has no second page. Reject mismatched
counts, duplicate groups, mixed years or the wrong geographic scope.

The City describes suppression for two or fewer businesses. A published
establishment count may have a blank corresponding job count. The fixture
contains trimmed 2025 Carlton and city Mining records from City of Melbourne
CLUE under CC BY 4.0. In JSON, partial flags missing job counts among the
returned rows. paging_complete refers to retrieval, not disclosure.

Exit 2 indicates invalid input or no published match, 3 missing time zone
data, 4 blocked or rate limited, 5 network failure and 6 changed or
incomplete data.
