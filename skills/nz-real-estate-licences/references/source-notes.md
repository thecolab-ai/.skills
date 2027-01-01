# Source notes

- Primary owner: Real Estate Authority
- Primary source: https://publicregister.rea.govt.nz/
- Data licence: REA copyright, https://www.rea.govt.nz/terms-of-use-and-privacy-statement/
- Declared outbound hosts: publicregister.rea.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

The public search uses GET with searchOption 1 (lic), 2 (ind) or 3 (org). Each name spelling uses a separate GET. Only a single matching licence ID triggers a detail GET on the same host. Names and licence numbers appear in query URLs. Avoid sharing logs. Contact fields and decisions are outside this lookup. The register FAQ explains delayed or withheld decisions.

Search rows must agree with the heading count, page size and active page. Records can change between requests. No register refresh schedule is assumed. The HTML generation comment gives a US-style timestamp with no zone. The CLI warns about pages over a day old and rejects dates over a day ahead of UTC. The generation time says nothing about when an individual record changed.

Fixtures retain trimmed register structure with synthetic identifiers and values. No source records are bundled. Exit 2 covers invalid searches and pages past the end, 4 blocked requests, 5 network failures and 6 changed or inconsistent pages.

A confirmed empty first page exits 0 with `results: []`. Inconsistent results exit 6.

The empty fixture retains the warning between search results and FAQs for `?searchOption=3&org=zzqxxvvq`. A licence number search returned the same warning. Checked 26 December 2026.
