# Food safety permits

- Authentication: none
- Last verified: 2026-12-27
- [Council dataset metadata](https://data.brisbane.qld.gov.au/api/explore/v2.1/catalog/datasets/food-safety-permits)

The CLI warns when data_processed is more than 72 hours old and
rejects future dates. It selects business details without phone numbers. A single
record can list multiple permit categories. The count is of matching records,
not individual permits. The two-row fixture comes from Brisbane City Council
(CC BY 4.0), filtered to names containing Woolworths.

The JSON export requests only the six business fields used for display.
Check the full export length against records_count before filtering. The
portal's LIKE matches words and can mix Sunnybank with Sunnybank Hills.
Apply exact suburbs and name or address substrings locally before pagination.
Address matching uses the two published lines joined with a space. Some
records have neither line. No phone numbers are requested.
The download is capped at 4 MB.

Pages are ordered by name, suburb, address and the source index. The index
is not a unique identifier. partial indicates a subset and paging_finished
means no further offset on this query. An invalid query or no match in populated data exits
2, blocked or rate limited exits 4, unavailable service exits 5 and
unreadable results or incomplete exports exit 6.

Brisbane City Council’s data portal disallows automated access to /api/ in robots.txt, including these requests. Check permission before use.

A verified empty permit export exits 0 with `results: []`. Unreadable data still exits 6.

When individual rows are invalid, meta.skipped_count and meta.skipped
identify the omissions. Report the warning with partial results.
Counts of matches exclude skipped rows.
If invalid rows leave no usable matches, the command exits 6.
