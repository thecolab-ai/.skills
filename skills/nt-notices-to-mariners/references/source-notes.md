# Source notes

- Primary owner: Northern Territory Government
- Primary source: https://nt.gov.au/marine/marine-safety/directions-and-notices/notice-to-mariners
- Data licence: Copyright Northern Territory Government. Reuse restricted.
- Declared outbound hosts: nt.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

One public GET contains both DataTables including all rows beyond the first
screen. Read the visible publication date and compare it with its numeric
ordering attribute. Ignore the local table's hidden timestamp and the page
template modification date. They need not represent notice publication.
No regular publication cadence or independent total is given. Validate
both tables, row counts, link hosts and paths, section labels and types.
Skip incomplete rows and all entries sharing an ambiguous PDF link.
Fail on an unreadable table or when no listed entries can be verified. Both live sections had entries.
Report a table with intact headings and an empty body separately, with
conditions unknown. Reject error text. The skill does not check PDF contents,
amendments or whether a notice still applies.

The sample follows observed markup and uses invented notices under the
[government copyright conditions](https://nt.gov.au/page/copyright-disclaimer-and-privacy).

The CLI fetches only the index. Some PDF links fall under `/_media/`,
reported as disallowed for crawlers in [robots.txt](https://nt.gov.au/robots.txt).
Check permission before accessing them.
