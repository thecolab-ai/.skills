# Source notes

- Primary owner: Thornton Auctions Ltd
- Primary source: https://www.thorntons.net.nz/
- Data licence: Copyright Thorntons Auctions. All rights reserved. https://www.thorntons.net.nz/terms-and-conditions
- Declared outbound hosts: www.thorntons.net.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

One GET of the homepage. Join each auction card to a unique calendar
entry by numeric ID. Its start field supplies a year for the visible
End label only after the day, time and NZST or NZDT agree. The visible
Start has no year. Check its day against a leap year and validate the
clock time without deriving a year. Require equal card and calendar
counts, then verify each ID independently.
Name skipped cards by ID or position if missing. An explicitly requested
unreadable card, no verifiable cards or no match after skips gives exit 6.
Read the venue only from the same card's location row.
Extract short viewing and collection notices from that card's description
when labelled or in a recognised sentence. Do not infer dates from them.
Counts cover current cards only. No independent total or update date is
published. The latest_data value in scripts/provenance.py is unknown.
Flag passed end times and warn on a wholly elapsed schedule.

The sample retains a trimmed calendar entry and card with substitute
title and location. Run scripts/test_contract.py offline and
scripts/smoke_test.py for a live check. Invalid filters or no match on a
readable populated board exit 2, access refusals 4, network failures 5 and changed,
paginated or inconsistent listings 6. A blank board with an explicit empty
calendar returns no listings and warns that the schedule is unknown.
Conflicting cards on an empty board or error text exit 6.

Allow at least ten seconds between requests as specified in robots.txt.
