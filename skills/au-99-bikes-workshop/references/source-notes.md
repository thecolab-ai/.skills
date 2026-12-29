# Source notes

- Primary owner: 99 Bikes
- Primary source: https://99bikes.com.au/pages/workshop
- Data licence: No open licence identified
- Declared outbound hosts: 99bikes.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

One public GET. The All Service Options table lists 59 repairs across 11
groups. The Service Add–ons section of the package table contains 11 rows.
Expand each price across exactly the stated number of package columns.
Read inclusion labels from the icon's aria-label. Preserve per-item markers
and minimums. Verify counts, groups, column headings and pricing notes.
Skip and identify individual invalid rates, including incorrect add-on
column totals. Reject merged headers and row spans because they can
shift prices in other rows.
Exact package lookups read the Full and Club price labels in the six
column headings. Preserve the published minimum price qualifiers.

Do not combine the two tables. In particular Hub Overhaul excludes bearings
and the With Service amount can differ from the package add-on rate. No
observed publication date or update schedule. Omit latest_data.

[Online terms of sale](https://99bikes.com.au/policies/terms-of-service)
cover purchases. The reduced fixture keeps sample fees and labels without
artwork, scripts, booking links or promotional material.
