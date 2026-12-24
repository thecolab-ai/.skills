# Source notes

- Primary owner: Northern Territory Electoral Commission
- Primary source: https://ntec.nt.gov.au/elections/past-elections/legislative-assembly/2024-territory-election/results
- Data licence: © NT Electoral Commission, NT Government copyright restrictions apply
- Declared outbound hosts: ntec.nt.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Read one division page. Daly and Katherine use the index's current-elections
links because the archive aliases returned 403. Require the exact 2024 archive
identifier in the metadata for every seat. No redirects to other hosts are allowed.

Reconcile first preferences with the summary, each movement with progressive
votes, and each count with formal votes and the quota. The last count must agree
with the elected candidate in the heading. The separate TCP columns can omit votes
included in the distribution. Karama has 4,147 formal votes but its TCP cells sum
to 4,136. Keep them out of the series.

Cross-check close results with the [NTEC election report](https://ntec.nt.gov.au/__data/assets/pdf_file/0011/1655039/2024-Territory-Election-Report.pdf).
The fixture preserves trimmed Blain table markup with artificial candidates,
parties, counts, dates and percentages. See [NT copyright terms](https://nt.gov.au/page/copyright-disclaimer-and-privacy).

The election host returned 404 for robots.txt. The NT government’s search exclusion does not affect division pages.
