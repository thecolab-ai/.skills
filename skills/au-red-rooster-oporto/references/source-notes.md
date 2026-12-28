# Source notes

- Primary owner: Red Rooster and Oporto
- Primary source: https://www.redrooster.com.au/sitemap/
- Data licence: Restricted. [Red Rooster](https://www.redrooster.com.au/terms/) and [Oporto](https://www.oporto.com.au/terms-and-conditions/) reserve rights.
- Declared outbound hosts: www.redrooster.com.au, www.oporto.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Both brands use the same sitemap and Restaurant JSON-LD structure. [Oporto directory](https://www.oporto.com.au/sitemap/) preserves mixed-case slugs. Read one directory and optionally the selected branch page only. Check the URL and brand, retain printed times and report missing days as unknown. Do not use order-specific times, placeholder menus or address selection.

Verified 324 Red Rooster links with 321 distinct URLs and 228 Oporto links with 227 distinct URLs. Airport links repeated. Darwin Airport showed no regular hours. Aspley listed midnight closing. The fixture uses trimmed page structures with invented details. [Red Rooster robots](https://www.redrooster.com.au/robots.txt) and [Oporto robots](https://www.oporto.com.au/robots.txt) exclude hidden menu paths.

One of the 321 Red Rooster URLs was labelled as a Base Menu test. Skip
it before matching or fetching a branch. Use the directory's exact URL
spelling for requests. Read telephone and hasDriveThroughService from the
same Restaurant record as the hours. An empty phone field is unknown.

A directory without usable branch links or a miss with skips exits 6.
Invalid input and misses in a complete directory exit 2.
