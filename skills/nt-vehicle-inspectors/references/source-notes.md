# Source notes

- Primary owner: Northern Territory Government
- Primary source: https://nt.gov.au/driving/rego/vehicle-inspections/authorised-vehicle-inspectors
- Data licence: Copyright Northern Territory Government. Reuse restricted.
- Declared outbound hosts: nt.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-26

One public page with area headings and unpaged tables. Require the known
headings, columns, category legend and closed rows. Missing or extra areas and
unmatched filters on populated tables fail the lookup. All 17 areas had rows on 26 December 2026.
If an area has only headers, flag partial coverage and retain verified
matches in other areas. Return 6 if no usable rows remain or an empty
area or skipped row could hide a match. Warn if generated over a day ago.
The server clock is read as Darwin local time (UTC+09:30 year round).
The dcterms.modified field gives page metadata only. The page states
no refresh interval or entry dates. Coverage and currency remain unknown.

Category cells mix semicolons and commas, sometimes with a repeated separator.
Keep their original text alongside the extracted letters. Phone values come
from visible text. The offline fixture uses invented directory entries and
labels with the observed table structure to avoid redistributing listings.

Missing or unreadable phones stay null. Warnings name incomplete and skipped listings, including invalid vehicle categories.
