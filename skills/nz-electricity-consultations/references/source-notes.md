# Source notes

- Primary owner: Electricity Authority
- Primary source: https://www.ea.govt.nz/projects/consultations/
- Data licence: Crown copyright CC BY 4.0 unless otherwise indicated
- Declared outbound hosts: www.ea.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

One GET lists all open consultations above a separate archive. Only the
archive responds to search and page (one-based). There is no total.
The keyword input does not echo the search. Check that the final URL
retains the requested keyword and page.
Load more still links to page 2 on later and empty pages. A short page
followed by a blank table confirms the end. A blank table after a full
page leaves the result partial. The keyword filter serves an empty
archive table for a no-match query without an explicit notice, so report
that reply as unverified with the total unknown. Report
partial results at the three-request bound or if starting after page 1. Reject
conflicting rows, within-page duplicates, pages with no new links,
short intermediate pages and mismatched title and button links.

Pages 4 and 5 shared the same 30 June 2026 battery storage consultation.
The overlap fixtures keep that row and one neighbouring row from each
page with styles and icons removed. Identical entries across pages are
counted once and the result is marked partial because gaps are possible. The source publishes no listing refresh timestamp.

The 23 October 2025 under-frequency event is the subject of a consultation
with an extended submission date of 15 February 2027. Use the date in
the submission label, never a year or date embedded in the title.
The Electricity Authority fixture keeps both open cards and the first
past entry with styling, icons and surrounding navigation removed.
