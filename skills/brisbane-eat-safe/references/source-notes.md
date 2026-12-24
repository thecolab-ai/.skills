# Food safety permits

- Authentication: none
- Last verified: 2026-12-23
- [Council dataset metadata](https://data.brisbane.qld.gov.au/api/explore/v2.1/catalog/datasets/food-safety-permits)

The CLI rejects a daily dataset with data_processed more than 72 hours old
or in the future. It selects business details without phone numbers. A single
record can list multiple permit categories. The count is of matching records,
not individual permits. The two-row fixture comes from Brisbane City Council
(CC BY 4.0), filtered to names containing Woolworths.

The JSON export requests only the six business fields used for display.
Check the full export length against records_count before filtering. The
portal's LIKE matches words and can mix Sunnybank with Sunnybank Hills.
Apply exact suburbs and literal name substrings locally before pagination.
The download is capped at 4 MB.

Pages are ordered by name, suburb, address and the source index. The index
is not a unique identifier. partial indicates a subset and paging_finished
means no further offset on this query. An invalid query or no match exits
2, blocked or rate limited exits 4, unavailable service exits 5 and stale
data, unexpected ratings or incomplete pages exit 6.

Brisbane City Council’s data portal disallows automated access to /api/ in robots.txt, including these requests. Check permission before use.
