# Source notes

- Primary owner: ACT Legislative Assembly
- Primary source: https://www.parliament.act.gov.au/functions/tru/act-register-of-lobbyists/act-register-of-lobbyists-full-list
- Data licence: CC BY-NC-ND 4.0 for Assembly content
- Declared outbound hosts: www.parliament.act.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Read the Assembly's single consolidated HTML table. The CLI checks its
caption, headings, category-specific profile links, row widths, identifiers
and closing tags. It rejects visible pagination. The page has no list
update date or published refresh interval. There is no independent way to
detect an omitted row in otherwise complete HTML.

The fixture keeps two company rows from the ACT Legislative Assembly and
omits surrounding content and presentation attributes. Single identifiers
can be unlabelled. Dual entries can have either label first. Retain the
printed text and split only at unambiguous labels. The links go to the
Assembly's individual profiles. The CLI never fetches those pages.

Follow the 20 second crawl delay in [robots.txt](https://www.parliament.act.gov.au/robots.txt).

A complete header-only register exits 0 with no entries. Registration remains unknown.
