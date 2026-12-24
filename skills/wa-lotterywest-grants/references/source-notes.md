# Source notes

- Primary owner: Lotterywest
- Primary source: https://www.lotterywest.wa.gov.au/grants/grant-recipients
- Data licence: © Lotterywest. All rights reserved.
- Declared outbound hosts: www.lotterywest.wa.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The public recipient table uses /api/grants/approved with grant-recipients
as the slug. The site's All option exceeds the service's 500-row cap.
Fetch up to ten pages sequentially, check page numbers, navigation flags,
stable totals, lengths and repeated boundaries. Concurrent edits can still
shift results. Restrict results to published entries in Granted or Acquitted
state. Only return the table's five fields. The fixture uses trimmed page
shapes with synthetic entries and counts because reuse rights are reserved.

No update schedule is stated. The oldest and newest readable table dates
are computed before filtering. The stale warning after 60 days without
a newer grant is a local caution. The source does not confirm payments.
