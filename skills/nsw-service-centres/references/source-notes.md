# Source notes

- Primary owner: Service NSW
- Primary source: https://www.service.nsw.gov.au/service-centre
- Data licence: © State of New South Wales (Service NSW) 2025, CC BY 4.0 with exceptions.
- Declared outbound hosts: www.service.nsw.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-26

The public location finder uses Drupal JSON:API at `/jsonapi/node/store`.
One GET requests published titles containing the term, centre paths and
status text. The response count, paging link and returned titles must
agree. Accents, quote marks and dash variants are normalised before
search. Only one match or a unique exact name on a complete page permits
a second GET. Hay matches Hay Service Centre ahead of Haymarket. Other
ambiguous searches show up to five examples and JSON lists readable
candidates from the first page. Unreadable records appear in `skipped`.
A missing candidate title prevents verification of a unique name. A
previous-page link contradicts a request for the first page.

The centre's canonical URL and title must agree with the directory.
The address, server-rendered notices and both daily schedules come from
the individual page. Notices include plain qualifications before the
hours list as well as embedded notice boxes. The calendar prints weekdays
and dates without years.
The CLI checks each date against the local calendar and supplies the
matching year, including across New Year. After midnight a cached page
may include yesterday. That extra day is validated and omitted only if
both displayed weeks are intact. On Monday a cached Sunday page covers
only the current week and carries a notice. Older starts and gaps fail validation. The source does not publish an independent
schedule refresh time. `latest_data` is the page's `dateModified`, which
can predate the rolling hours table. Client-side notices may be absent.
Always link to the page for changes. A day with unreadable entries is
skipped by date without shifting the remaining days. This includes
hours marked as deleted or hidden inline. Separate sections
supply local services, qualifications, payment methods and the summary
facility list. The longer accessibility guide is outside this lookup.

JSON has `meta` and `results`. Exit codes are 2 for invalid, ambiguous or
unmatched names, 3 for missing zone data, 4 for blocks or throttling,
5 for upstream failure and 6 for unverifiable data.

Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for one
live lookup. Fixtures are trimmed Newcastle directory and page extracts
from 23 December 2026 with whitespace adjusted.
© State of New South Wales (Service NSW) 2025, CC BY 4.0.

Robots.txt excludes the Wauchope service centre path from automated access.

On 26 December 2026 the title filter Zzxqnoexistingcentre produced
empty.json (JSON:API metadata omitted). The self link reorders the
parameters. Check both this link and the final request URL.
