# NSW.net public library directory

- Source: https://www.nswnet.net/libraries-list
- Authentication: none
- Last verified: 2026-12-27

Parse only the public features array and its map popups. The paginated
library services list is separate. No map provider, export, detail
page or script execution is needed. The map contained 365 unique
directory IDs, one with an address in Victoria. Check both street
lines and preserve the related library label and link.

latest_data comes from article:modified_time, month/day/year. The
retrieval date check permits one day ahead of UTC. A page older than
two years triggers a warning. Fewer than 330 pins fails the page check.
The directory count includes skipped pins. Withhold invalid entries and
every copy of a repeated valid ID. Identify skips by position and name
when readable. With any skips, a filter miss exits 6 because a skipped
pin could match. There is no independent map total or guarantee that
every branch is pinned.

The reduced fixture keeps four map entries. Run scripts/test_contract.py
offline and scripts/smoke_test.py for a live Newcastle search. Invalid
or unmatched filters exit 2, access refusals 4, network failures 5 and
inconsistent sources 6.
