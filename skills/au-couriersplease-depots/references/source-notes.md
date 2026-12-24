# Source notes

- Primary owner: CouriersPlease
- Primary source: https://www.couriersplease.com.au/help-centre/depot-locations
- Data licence: CouriersPlease copyright, see SKILL.md
- Declared outbound hosts: www.couriersplease.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

One GET returns visible depot links and the Nuxt data that feeds the
individual depot pages. Match each slug, label and address against the
visible cards and verify the pagination total. The address field can
differ from map text. Use the directory spelling. The record's updatedAt
is an edit timestamp with no guarantee of hours being checked then.
The fixture retains a trimmed card layout and Nuxt references with
invented values to avoid bundling copyrighted content.

Robots.txt excludes /api/redirects, which this lookup does not use.
