# Source notes

- Primary owner: Tracknet Transport
- Primary source: https://www.tracknet.net/welcome/summer
- Data licence: All rights reserved. No open licence identified.
- Declared outbound hosts: www.tracknet.net
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

One GET reads all seven tables on the public summer page. Check the
season in both the introduction and the schedule heading. latest_data
is the published operating period, with no page update date supplied.
No cache. Check the end date against the local NZ day.

Expect the current set of table headers and timed row counts. Queenstown
has a redundant opening row tag. Count complete data cells. Kepler has
an untimed package row with an unclosed cell. Skip only that promotion.
Keep am/pm times, asterisks and parenthetical stopovers as printed.

Invalid table names exit 2, missing time zone data 3, blocked requests
4, network failures 5 and changed or expired schedules 6. Treat
departures as unknown on failure. The trimmed table fixture substitutes
sample labels and times during offline tests. Run scripts/test_contract.py
offline and scripts/smoke_test.py for a live check.
