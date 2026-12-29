# Park work schedules

- Source: https://data.brisbane.qld.gov.au/explore/dataset/work-schedules-grass-cutting/
- Authentication: none
- Last verified: 2026-12-27

The Explore API v2.1 records page is ordered by date of cut
descending then park number, location and upload time. Ties and changes
between requests can affect paging. The API window ends at 10,000 rows.
On a zero for a multiword park search, check the grouped park and location
names for equivalent spellings and retry only matching names. A conflict
between the index and an empty records page is an error.
Keep the source location even if the park fields are null. dateofcut is
the record date even for "Not able to service". nextcutdate can predate
scheduledstartdate. Never combine these fields. latest_data is the latest
upload timestamp on the page. A client check rejects uploads dated in
the future and warns on uploads over seven Brisbane calendar days old.

The two-row fixture is a trimmed extract for D1917 from Brisbane
City Council, CC BY 4.0. Run scripts/test_contract.py offline and
scripts/smoke_test.py for a live check. Bad inputs or offsets past the end exit
2, blocked requests 4, network failures 5 and malformed data 6.

Brisbane City Council’s data portal disallows automated access to /api/ in robots.txt, including these requests. Check permission before use.

A verified list with zero visits exits 0. Check the source before assuming there are none.

When individual rows are invalid, meta.skipped_count and meta.skipped
identify the omissions. Report the warning with partial results.
Offsets advance by the full source page, including skipped rows.
If invalid rows leave no usable matches, the command exits 6.
