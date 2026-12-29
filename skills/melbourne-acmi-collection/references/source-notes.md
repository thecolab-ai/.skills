# Source notes

- Primary owner: ACMI
- Primary source: https://api.acmi.net.au/
- Data licence: CC0 collection metadata
- Declared outbound hosts: api.acmi.net.au, www.acmi.net.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-27

[ACMI Labs](https://github.com/ACMILabs/acmi-api#licences) distinguishes
metadata from software and media. The fixture trims CC0 metadata from
`/works/108732/`, `/works/114946/` and `/works/90006/`.

GET `/search/` with query, field=title, resource=works, size=10 and page.
The endpoint can return a next link even with zero hits. Check the query
and neighbours when supplied. Use count and requested page for coverage.
Never follow the HTTP navigation links. Construct requests on HTTPS.
ACMI distinguishes some accented spellings. For example, Pokémon
finds work 60827 while Pokemon returns different records. In automatic
mode, a title with Latin marks can take two sequential GETs. Check page
one first to choose the spelling consistently across pages. Do not retry
an error or combine result counts. The literal and folded options each
select one spelling and request only the specified page.
For a detail lookup GET `/works/<id>/` and verify the ID.

Only return records explicitly marked unpublished=false. Exclude duplicate
IDs within a page. Report skipped positions from 1 and readable titles
and IDs only for public records. Preserve the role for each entry in
`creators_primary` and `creators_other`. Search metadata may
have fewer date fields than detail records. Preserve the supplied years
and notes. The public website uses /works/<id>--<slug>/ for catalogue links.
No per-record refresh time or guarantee of immediate indexing identified.

The www.acmi.net.au robots.txt requires 10 seconds between requests and excludes /api/ on that host. Collection queries use the separate api.acmi.net.au host.

A verified zero on page one exits 0. The live zero-hit fixture for `zzqxzzxqvwr` includes a page-two link and null max_score. Verify its query and the final HTTPS URL.
