# Source notes

- Primary owner: New Zealand Health Practitioners Disciplinary Tribunal
- Primary source: https://www.hpdt.org.nz/Statistics/Annual-Statistics
- Data licence: Tribunal copyright. No general reuse licence found.
- Declared outbound hosts: www.hpdt.org.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Read the unfiltered Annual Statistics page in a single GET. No form
submission. The year selector may lack the newest table year. Match
the 13 displayed headers and return the labels and counts from the
main table only. Require consecutive years from 2004 and warn if the latest predates
the previous New Zealand calendar year. There is no stated refresh
interval. Reject future years, unexpected pagination and exclude both copies of a duplicate.
Damaged rows are reported separately. If a charge cell cannot be read,
only a lower bound can be checked against the footer. A miss in a partial
table is a verification failure.

At verification the last two rows had blank years. Exclude these from
year and profession results. Include their reported numeric cells in
the check against the first footer count. The footer has one fewer count
than the body, so do not assign its remaining cells to columns.

The fixture uses the page's table structure and header labels with
synthetic professions and figures. No case records are included.
