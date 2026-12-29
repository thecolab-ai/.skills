# Source notes

- Primary owner: NSW Government
- Primary source: https://www.nsw.gov.au/grants-and-funding
- Data licence: CC BY 4.0 with exceptions
- Declared outbound hosts: www.nsw.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-27

The public finder uses a read-only JSON POST to
https://www.nsw.gov.au/api/v1/elasticsearch/prod_content/_search.
Request only published grant content with subtype grant and date ranges
intersecting the query instant or future. The publication flag is separate
from application dates. Check exact totals, complete shards and unique IDs
across pages of 200, with a 2,000-record safety limit. Concurrent edits
can change the index. Recheck the grant itself before relying on a date.

For funding, prefer grant_amount_text over the numeric fields. The index
can pair variable amounts with nominal $1–$2 bounds. When text is absent,
use the stated kind and corresponding single figure, minimum or maximum.
The 2027 STEM Equity page displays its zero-based range as an upper limit.
The 2027 Mobile Preschool page omits the zero single figure.

Convert Unix milliseconds to Australia/Sydney. Older rounds can appear
alongside a future round. Drop expired ranges individually. On verification
the 2026 Mobile Preschool Funding finder end was midnight on 1 January 2027
and its grant page printed 31 December 2026. Preserve the index instant and
flag this ambiguity for all midnight ends.

Fixture adapted from four public NSW Government finder records. Fields
and count trimmed. © State of New South Wales. For current information
go to www.nsw.gov.au. CC BY 4.0 with exceptions as linked in SKILL.md.

The NSW Government’s robots.txt excludes /search/ and /search? paths, which this lookup does not use.

If a filter finds no match and any records were skipped, the command exits 6.
A verified empty listing exits 0. No grants listed. Other opportunities remain unknown.

The empty fixture is the public search response with an additional exact `title.keyword` filter for `ZZZNOTAREALITEM999`, omitting only the elapsed time. All five shards succeeded and the exact hit count was zero.
