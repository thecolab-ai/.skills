# Fixture source

- Authentication: none
- Last verified: 2026-12-23

The [West Australian Football League](https://wafl.com.au/fixtures-and-results)
embeds the selected season, competitions, rounds and matches in public
Nuxt page data. One read includes the default tables, without pagination.
Check each table's body row count against its match references. A malformed
match is identified by competition, round and ordinal position. The
fixture file contains a small selection of match facts with references
renumbered. Checked on 2026-12-23.

The unhydrated HTML displays the UTC clock. Keep each Z timestamp and
convert to Australia/Perth. West Perth v East Fremantle starts at
11:15 UTC (19:15 AWST) on 25 March 2027, in agreement with the
[launch story](https://wafootball.com.au/news/grand-final-re-match-and-historic-double-headers-in-2027/).
That story and the fixture page reverse the two Friday League start times.
The [WAFLW article](https://wafootball.com.au/news/2027-atco-waflw-fixtures-revealed/)
also has conflicting dates in its Round One list. Preserve the fixture
page timestamps and surface the discrepancy.

Exit 2 means invalid input or no listed match. Blocked requests return 4,
network failures 5 and unreadable or inconsistent fixtures 6.
