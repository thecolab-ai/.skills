# Source notes

- Primary owner: Australian Government Department of Home Affairs
- Primary source: https://immi.homeaffairs.gov.au/what-we-do/whm-program/status-of-country-caps
- Data licence: CC BY 3.0 Australia for covered material
- Declared outbound hosts: immi.homeaffairs.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

One public GET per lookup, with local filtering. Use the reuse terms linked in
SKILL.md. The publisher warns of up to 48 hours of lag. No per-country
timestamp is available. Read the day-first pageModified date, reject future
edits and edits before the current July–June program year. Use Australia/Brisbane
(AEST, UTC+10 throughout the year) for the date check. The page states that
applications open on 2 July AEST, so return unknown during the 1 July rollover.

Read the three headings and all rows between the application status and
ballot headings. Remove zero-width spaces from labels and numbers. Cross-check
linked countries against the separate ballot list even on rows with an
unexpected cell count. Do not follow links.
Extract general opening and cap scope notes only when printed above the
table. Prefer an exact normalised country label over an alias, even
when the exact row is unreadable.
Exit 2 for invalid input or an unlisted country, 3 for missing zone data,
4 for blocking or throttling, 5 for fetch failures and 6 for unverifiable data.

Unknown cap amounts or statuses remain null. Warnings name affected
countries. Skip rows missing a country or with an unexpected cell count.
A miss after a skipped row exits 6. Conflicting ballot links or lists
invalidate the table.
