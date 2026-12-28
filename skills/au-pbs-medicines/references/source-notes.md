# Source notes

- Primary owner: Pharmaceutical Benefits Scheme
- Primary source: https://www.pbs.gov.au/search
- Data licence: Personal general reference only, see SKILL.md
- Declared outbound hosts: www.pbs.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Search reads the public medicine results with a URL-encoded term. A single
page must account for the stated number of groups and each group's item
codes. The explicit no-results page echoes the search term and omits
pagination. It returns exit 0. Narrow a multi-page search. A failed search cannot establish
absence from the schedule or lack of subsidy.

Item pages use the labelled Quantities & Cost table. The parser supports
summary prices, brand-only prices and mixed tables with separate premium
rows. Manufacturer names come from the manufacturer link title. Keep notes
with the brand row that supplied them. Distinguish the
packs/units DPMQ layout from the maximum amount DPMA layout. Preserve
fractional pack counts as published. Preserve the literal Nil
when listed for patient charge or safety net. Only a full-width brand cell
can use the summary without separate prices. Skip malformed brand rows.
Unknown layouts, unclosed rows, broken summaries or a table without verified
brands fail closed. No PDF, historical schedule, pharmacy stock
or concession calculation is included. Fixtures preserve trimmed page
structure with invented medicines, codes and amounts.
