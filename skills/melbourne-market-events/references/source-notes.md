# Source notes

- Primary owner: Queen Victoria Market
- Primary source: https://qvm.com.au/whats-on/
- Data licence: © Queen Victoria Market. All rights reserved.
- Declared outbound hosts: qvm.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

One public GET, no cache or known publication cadence. Verify the
overall event count against month counts and cards. Ignore the dynamic
On now badge. Keep the accessible date label separate from the start
and end in the card’s data-dates field. Check both printed endpoints against the range.
A single printed date must fall within the range and on or after today
in Australia/Melbourne. Skip stale or inconsistent cards. The schedule can contain recurrence without hours.

Read visible category labels only when their links agree with the card’s
data-types list. Unverified tags leave categories unknown and add a warning.
For skipped cards, skipped_titles follows the same order as skipped.

Return a partial list if individual entries cannot be verified.
The hidden filter message is present even on populated pages.
A zero count without a verified empty listing, unusable cards,
unexpected pagination and count mismatches exit 6.
Other errors are invalid input (2), missing time zone data (3), blocked
or rate limited (4) and network failure (5).

The reduced fixture uses synthetic titles, links, prices and schedules.
Run scripts/test_contract.py offline and scripts/smoke_test.py for
fixtures and one live request.
