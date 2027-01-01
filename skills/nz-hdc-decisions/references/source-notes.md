# Source notes

- Primary owner: Health and Disability Commissioner
- Primary source: https://www.hdc.org.nz/decisions/search-decisions/
- Data licence: HDC copyright, restricted reuse (see SKILL.md)
- Declared outbound hosts: www.hdc.org.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

One public GET for filter-year and optional filter-group-providers,
filter-occupations, filter-rights and page. Confirm the selected options,
both page counters where present and 12 entries on non-final pages.
Check decision links against the selected year. The listed date can fall
in a later year. Flag duplicate links, invalid tags, dates before the
selected year and future dates as skipped. Fail if no card can be read.
HDC returns HTTP 404 for page numbers beyond the last page.
HDC uses Sept for September. A valid empty search can omit the listing
entirely, so it cannot establish a zero count. No update schedule is assumed.

The fixture trims the search markup and substitutes synthetic decision
content and paging values. No decisions or case data are bundled.
[Copyright and reuse](https://www.hdc.org.nz/copyright/).

A first page with the selected filters and no list exits 0 as partial, with the total unknown. HDC gives no message, so it cannot confirm there are no matches. Say none were shown, not that none exist. A later page with no list exits 6, since HDC answers out-of-range pages with HTTP 404 (exit 2).

The trimmed empty.html captures the 26 December 2026 index search for
1998, Midwife and 4(1). The selected filters led directly to the footer.
The final URL must preserve all requested filters and the page.
