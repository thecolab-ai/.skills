# Source notes

- Primary owner: Thames-Coromandel District Council
- Primary source: https://www.tcdc.govt.nz/Our-Services/Transport-Roads-and-Road-Safety/Road-and-Highway-Conditions
- Data licence: Personal non-commercial viewing under council terms
- Declared outbound hosts: www.tcdc.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

One public GET of the Road and Highway Conditions HTML. No cookies,
external links, PDF downloads or cached data. No published refresh
cadence. Specific notices share an accordion with two generic NZTA
information panels, excluded by exact heading. Check panel boundaries,
paragraph coverage and the sidebar weekly report link. The related
travel times PDF is included only when a single council link bears
that label. Neither document is fetched. The fixture
keeps the HTML structure with synthetic notice and schedule text.

The two general panels alone cannot verify an empty local list and exit 6.
If the page structure and weekly link still validate, the error retains
the separate schedule in `meta.schedule` with no notice total.
Invalid options and misses on a complete, populated list exit 2, blocked or rate-limited requests
4, network failures 5 and unexpected pages 6. An unreadable notice
with intact boundaries or a duplicate heading is listed under skipped
and flagged partial. This includes panels with struck-out headings
or text. Redirects, next-page links and misses on a partial list exit 6.

The exclusions in Thames-Coromandel District Council robots.txt do not cover the pages used here.
