# Source notes

- Primary owner: Blackhawk Network (Australia) Pty Ltd
- Primary source: https://www.ultimategiftcards.com.au/all-retailers/
- Data licence: All rights reserved
- Declared outbound hosts: www.ultimategiftcards.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

One public GET, no account, card lookup or client-side interaction. Read the
card filter names and each retailer's overlay. Match listed card URLs to the
filter tags and check the shopping methods against visible wording. Preserve
qualifications before that wording. The current directory has 137 retailers
and 18 card types. The parser rejects fewer than 110 retailers or 15 card
types, inconsistent counts and pagination markers. There is no independent
total or published refresh schedule.

Use the offset-aware article modification timestamp. Reject future dates
and warn about pages modified over 365 days ago as a client freshness check. Individual
entries may change separately. The [terms](https://www.ultimategiftcards.com.au/terms-conditions/)
do not guarantee continued participation. Fixtures use reduced markup,
example merchants and substituted restriction text. No logos or card images.
