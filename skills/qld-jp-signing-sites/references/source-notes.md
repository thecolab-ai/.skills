# Source notes

- Primary owner: Queensland Government
- Primary source: https://www.qld.gov.au/justice/justices-peace-jps/find-jp-or-cdec
- Data licence: Creative Commons Attribution 4.0
- Declared outbound hosts: www.qld.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

One GET returns the site's full window.rawData array, public page alerts
and the list of linked venues. Pagination is local to the browser. The CLI
checks every embedded name against the HTML links before filtering and
rejects missing links, external pagination, duplicate names, changed schema,
invalid coordinates, future timestamps and truncated pages. Only public
venue fields are selected. No contacts or personal register data are used.

No guaranteed refresh interval. The CLI rejects DCTERMS.modified dates
over 180 days old as a precaution. Individual venue timestamps can be
older, and the page modification date does not verify hours. Published
exceptions can be historical. A site may have table hours only (Bulimba)
or list a session in the text without a corresponding table entry (Childers).

The trimmed HTML fixture contains selected fields, links and a shortened
notice from 23 December 2026. © The State of Queensland 1995–2026,
[CC BY 4.0](https://www.qld.gov.au/legal/copyright). Formatting changed.
Run scripts/test_contract.py offline and scripts/smoke_test.py for those
fixtures and one live lookup. No match or invalid input exits 2, blocked
or rate limited 4, network failure 5, stale or invalid source 6.
