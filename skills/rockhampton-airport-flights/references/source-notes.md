# Source notes

- Primary owner: Rockhampton Airport
- Primary source: https://www.rockhamptonairport.com.au/
- Data licence: Rockhampton Airport copyright
- Declared outbound hosts: www.rockhamptonairport.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

One GET returns two copies of both tables. Validate the copies, column
headings, airline image alt text and all row structures. Count each
direction once. Fail if either direction lacks the current local date
or contains schedules more than a day away. The site gives no independent
row count. No separate flight radar or airline request is made.

The fixture keeps trimmed table markup with synthetic values and
tests an estimated arrival after midnight on New Year's Day.
