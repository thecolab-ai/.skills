# Source notes

- Primary owner: Northern Territory Government
- Primary source: https://nt.gov.au/marine/recreational-fishing/possession-and-size-limits/possession-limits-for-fish
- Data licence: NT Government copyright, see SKILL.md
- Declared outbound hosts: nt.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

One GET of the NT possession summary. No visible paging or fixed revision
interval. The dcterms.modified field gives the publication page's timestamp
only. Currency of law is unknown. Use the fixed general and exempt table
headings, at least 18 and 9 data rows respectively, and all five accordion
sections. The residual row must be the last verified personal limit.
`protected_entries` comes from the list items in the protected section.
The complete section wording is preserved separately. Blank cells
in the residual fish row are unknown. Missing flags in the exempt table
mean there is no such column there.

Exit 2 covers unmatched or invalid input, 4 blocked or rate limited, 5
unavailable and 6 changed or incomplete summary data.

Keep `warnings` and the `meta.skipped` count with partial results. A search
without a verified match on a partial page exits 6. Incomplete shared
controls also give exit 6.

The NT Government’s robots.txt permits the public pages used here and excludes paths such as `/_media` and `/search`.
