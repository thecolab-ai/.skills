# Source notes

- Primary owner: New Zealand Ministry of Health
- Primary source: https://consult.health.govt.nz/consultation_finder/
- Data licence: No explicit reuse licence identified
- Declared outbound hosts: consult.health.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Read the public finder with optional keyword, st and b_start (zero-based
offset). There is no set update cadence. Count the consultation cards,
verify the state and dated label, and reconcile page number and total.
A selected ID must appear exactly once on that page. Skip every card
with a repeated link, since dates or states can disagree. Compare the notice heading,
primary and secondary sidebar dates with the finder. Do not treat
an opening date on an open search card as a closing date.

The fixtures keep two public titles, links and dates, with pagination
adjusted to the sample. Descriptions and contact details are omitted.
The site's robots.txt specifies a five-second crawl delay and excludes
respondent pages. No respondent pages, submissions or forms are accessed.

The empty.html fixture retains the finder controls, message and list for st=open&keyword=zzqxwv89137.
