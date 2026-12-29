# Source notes

- Primary owner: Braziers
- Primary source: https://braziers.co.nz/for-renters/properties-for-rent/
- Data licence: Unknown; verify the source's reuse terms
- Declared outbound hosts: braziers.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Fetch the directory and https://braziers.co.nz/property-sitemap.xml once
each. www.sitemaps.org is the XML namespace only. No listing detail, map,
agent contact, form or account requests. Fixtures retain trimmed structures
with invented addresses, titles, references and amounts.

Require a single complete page with consistent visible and embedded totals.
Match lastmod by exact listing URL. latest_data is the newest page
modification among results. No refresh schedule published. Flag missing,
future or older than seven days as partial. This threshold is a caution
chosen here. An old edit alone does not establish a listing has expired.

Unknown counts and skipped or duplicate cards make the directory partial.
Exit 2 means invalid input or no match, 4 blocked or rate limited, 5 fetch
failure and 6 changed or incomplete source or no verifiable match in
damaged data. JSON errors have an empty results array.

Matching zero counts and no listings return an empty result without a sitemap request. A filter miss on a populated list exits 2.
