# Source notes

- Primary owner: Lotterywest
- Primary source: https://www.lotterywest.wa.gov.au/results
- Data licence: All rights reserved
- Declared outbound hosts: www.lotterywest.wa.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The public results site uses https://www.lotterywest.wa.gov.au/api/games.
One GET returns recent draws grouped by game ID, with no paging or revision
timestamp. Exclude upcoming draws and legacy Monday and Wednesday games.
Check the title and ID, numbered ball maps against their display strings
and counts of balls and divisions. Cash 3 can have numeric prize fields.
Fixtures mirror the response shape with invented data.

The freshness check flags a window older than a day for daily draws,
three days for Millionaire Medley or a week for weekly games. It does
not verify publication on the day of a draw. Blocked requests, malformed
responses and absent results are errors. An unreadable or duplicate draw
is listed under skipped. No results are cached or bundled.
