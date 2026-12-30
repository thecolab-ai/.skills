# Source notes

- Primary owner: NSW Caselaw
- Primary source: https://www.caselaw.nsw.gov.au/browse?display=all
- Data licence: https://www.caselaw.nsw.gov.au/policy conditional authorisation for judicial decisions
- Declared outbound hosts: www.caselaw.nsw.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-27

The Browse form populates its pages with public JSON at
[Browse list](https://www.caselaw.nsw.gov.au/browse/list?years=2026&sort=decisionDate%2Cdesc&page=0&size=50).
Use the form's court and tribunal IDs with the year, sort, zero-based
page and size. Its earliest year value groups all years before 1999.
Check citation year and any requested court against every visible record.

Require a PUBLISHED status and an explicit false restricted flag before
reading any decision metadata. Exclude restricted rows from the response.
Check page counters, order and Sydney dates against decisionDateText.
A conflicting court or citation year, including a conflicting `mncYear`,
invalidates the page. Skip every public entry sharing a repeated decision
ID on the page because its link is ambiguous. Other malformed
entries are identified by row number and, for verified public entries,
a valid citation when available. `before` retains the source text, including
line breaks for panels. NSWLEC uses two repeated courts parameters because
judges and commissioners have separate IDs in Browse.
The site supplies no index timestamp. Publication policy varies by court.
Never infer that all decisions have been published.

The [robots file](https://www.caselaw.nsw.gov.au/robots.txt) excludes
decision, search and asset paths. The CLI only uses the browse endpoint.
It returns links for human verification under the
[linking policy](https://www.caselaw.nsw.gov.au/policy).

The fixture uses public dates, flags, citations and IDs with synthetic titles
and a synthetic restricted marker. Run `scripts/test_contract.py` offline
and `scripts/smoke_test.py` live.

A verified response listing no decisions succeeds with empty results. Pages past the end exit 2.

The 1999 NSWCATAP browse query on 26 December 2026 returned
tests/fixtures/empty.json. Verify every query parameter in the final URL
because the response does not echo the citation year or tribunal filter.
