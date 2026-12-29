# Source notes

- Primary owner: Australian Maritime Safety Authority
- Primary source: https://www.amsa.gov.au/vessels-operators/port-state-control/refusal-access-list-and-letters-warning-list
- Data licence: CC BY 4.0 for covered material
- Declared outbound hosts: www.amsa.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

One public GET for the refusal section. Match the linked groups to their
headings. Each ship has a heading, duration and a two-column table with
labels and values separated by paragraphs or paired line breaks. Match the
ship name and IMO across both, preserving the original duration text.
A missing or extra table inside a single direction skips just that entry.
The fixture retains selected entries across the date groups.

AMSA states no regular update interval here. Dates lack times or zones.
Keep the page date visible, check against the Australia/Sydney calendar
(AEST/AEDT) and reject future updates. Individual issues newer than the
page or expiries earlier than issue are unverified. A dash for reason
means unknown. See SKILL.md for attribution.

Exit 2 for invalid filters or no match in verified complete data, 3 for
missing timezone data, 4 for refusal or throttling, 5 for fetch errors
and 6 for unverifiable data or no match with skipped directions.

AMSA robots.txt excludes /search/ and requests at least 10 seconds between requests, including across runs.
