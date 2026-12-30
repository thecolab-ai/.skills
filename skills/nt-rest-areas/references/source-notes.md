# Source notes

- Primary owner: Northern Territory Government
- Primary source: https://nt.gov.au/driving/safety/road-rest-stops-in-nt
- Data licence: Copyright Northern Territory Government. Reuse restricted.
- Declared outbound hosts: nt.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-26
The public page groups four Stuart Highway sections and two other highways under accordion headings. One GET includes all six tables. Check headings, header associations, complete markup, the page modification date and the Darwin generation time. The publication has no stated update interval. Warn when the page was generated over a day ago. Reject times more than five minutes ahead.

Distance text preserves typos and directional labels. For example, on verification the Bridge Creek and King entries disagreed about the distance between those stops. No reconciliation or route calculation is performed. Some facilities cells contain only a nonbreaking space and some rows have just two cells. Both cases return null for facilities. The fixture uses synthetic entries because reproduction is restricted.

All six sections had stops on 26 December 2026. If a section has only
headers, return verified matches from other sections with a partial coverage
warning. A filter miss on an incomplete page or a page without any usable
stops fails verification. A complete read can yield zero local matches.
