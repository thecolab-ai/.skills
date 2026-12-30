# Source notes

- Primary owner: New Zealand Certified Builders Association
- Primary source: https://www.nzcb.nz/find-your-builder/
- Data licence: No open licence found. NZCB prohibits using directory contact details for marketing or sales.
- Declared outbound hosts: www.nzcb.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Search makes one GET to the public WordPress /wp-json/wp/v2/search endpoint,
restricted to the businesses subtype. Search collapses whitespace and
otherwise preserves the terms unless `--plain` is requested.
Punctuation variants can return different candidate
sets on the site. Returned names retain the publisher's spelling. This is a site search for business
profiles. Results may differ from the interactive [builder directory](https://www.nzcb.nz/find-your-builder/).
Only use slugs from public profile paths. No private membership records,
contact details or form submissions. The profile command reads one HTML
page, checks the canonical social metadata and extracts the displayed area
spans and service terms. Profile publication does not date individual fields.
No published update cadence.

Fixtures keep a trimmed response shape and profile spans with a fictional
business name. Empty first pages exit 0. Exit 2 invalid request or page past the end, 4 blocked or
limited, 5 unavailable, 6 schema mismatch. JSON errors have empty results.
[Privacy policy](https://www.nzcb.nz/privacy-policy/).
