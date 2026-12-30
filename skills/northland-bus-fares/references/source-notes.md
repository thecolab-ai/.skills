# BusLink fare tables

- Authentication: none
- Last verified: 2026-12-23
- Index: https://www.buslink.co.nz/fare-information
- Copyright: https://www.buslink.co.nz/copyright
- Publisher attribution: https://www.nrc.govt.nz/

One GET per lookup, to the general CityLink and SchoolLink page or the
specified regional route page linked from the service index. The NRC domain
is for publisher attribution only. There are no additional fare pages behind
pagination on these routes. The page footer year gives no effective date.

The Kaitaia town service has no fare table on its timetable page. Pukenui’s
page title and URL use Kaiataia, while the actual fare rows use Kaitaia.
Ahipara has an entirely empty last column. Ahipara and Pukenui list a free
SuperGold fare in the table and specify off-peak hours separately. Always
include both. Mid North route 3 has missing prices even for some different
places. Do not fill from route 2 or reverse the table.

An unreadable, withdrawn or misaligned fare row is named and skipped if
the table structure and other rows can be verified. Unexpected row counts,
titles, pagination, column headings or a wholly unreadable table exit 6. Check
the row counts before updating ROUTES. Bad arguments and unmatched labels
exit 2, refusals and rate limits 4, other network errors 5. Fixtures preserve
trimmed HTML structures with example prices, locations and rule text.
