# Source notes

- Primary owner: Magnetic Island Ferries
- Primary source: https://magneticislandferries.com.au/walk-on-passenger-pricing/
- Data licence: Copyright Magnetic Island Ferries. No open licence identified.
- Declared outbound hosts: magneticislandferries.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

The official walk-on page advertises a [public JSON representation](https://magneticislandferries.com.au/wp-json/wp/v2/pages/4445?_fields=link,modified_gmt,content).
One request reads the rendered HTML, canonical link and modified_gmt. The page
has no pagination. Reject changed passenger groups, missing tables, protected
content and future revisions. Warn on revisions over 366 days old. No published cadence.
The third table covers parking and is excluded.

Checked ticket prices and standard pass totals against the operator's
[FAQ](https://magneticislandferries.com.au/frequently-asked-questions/), and
resident fares and printed per-trip amounts against the public HTML.
Fixture prices are synthetic because no open reuse licence was identified.
