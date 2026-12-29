# Source notes

- Primary owner: Australian Press Council
- Primary source: https://presscouncil.org.au/latest-adjudications
- Data licence: © Australian Press Council. Restricted reuse, see terms and conditions.
- Declared outbound hosts: presscouncil.org.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

The first page uses publication labels and DD-Mon-YYYY dates inside
numbered cards. Skip cards and decision headers inside hidden or
withdrawn containers. Later pages can still mark page one as current. This
lookup does not follow that pager. There is no overall update date or
regular release interval.

Number queries read each document sitemap listed by sitemap.xml. Candidate
paths come from numeric prefixes and a small set of archive exceptions.
The [older listings](https://presscouncil.org.au/latest-adjudications?_pagination=23)
and decision headers show why a numeric path can belong to another
decision. Recheck all exceptions against the live sitemap. Compare the number,
both publication labels and canonical URL on each decision page. For
example, the listing for 1510 has used a URL starting with 1010. Never
use a slug as evidence of the adjudication number. The report dates
can differ even where both the number and publication are the same.

The fixture uses trimmed structural markup and invented titles and
paths. No decision text is included. scripts/test_contract.py runs
offline. scripts/smoke_test.py also checks the live first page.
scripts/provenance.py supplies standard response envelopes.
