# Source notes

- Primary owner: Australian Government Department of Education
- Primary source: https://www.education.gov.au/early-childhood/providers/compliance-and-enforcement/enforcement-action-register
- Data licence: © Commonwealth of Australia, CC BY 4.0 with exclusions
- Declared outbound hosts: www.education.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Use the visible Last updated date. The page metadata can be newer.
Check it against Australia/Sydney and refuse future updates and warn on ones
over 180 days old. This is a conservative warning threshold for a rolling
register, independent of the dates of individual actions.

Check the full unfiltered result range and count before applying local
filters. Exact state names and codes use the published final comma-separated
location component. Sanctions use the entire printed label to distinguish
“Without Conviction” from “Conviction (Criminal Code)”. Reject a second page or truncated register. Entry numbers are
one-based positions for that retrieval only. Group by row wrapper
because some records close the definition list more than once.
The source can omit the service type, sanction label or end date.
A missing provider, location or effective date makes an entry unverifiable.

The fixture retains three company entries from the December 2026 page
with the displayed count adjusted. Run scripts/test_contract.py offline
and scripts/smoke_test.py for live verification. Exit 2 means invalid
input or no match, 3 missing time zone data, 4 blocked or limited,
5 network failure and 6 changed or unverifiable data.

A verified empty listing returns exit 0. Exit 2 still covers a filter miss on a populated list.
