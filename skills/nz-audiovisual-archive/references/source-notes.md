# Source notes

- Primary owner: Ngā Taonga Sound & Vision
- Primary source: https://www.ngataonga.org.nz/search-use-collection/search/search-results/
- Data licence: All rights reserved
- Declared outbound hosts: www.ngataonga.org.nz
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-27

The public search client uses GET /api/v2/collection/search/ with search,
page and optional available_online=true. Compare each reference to the
relative record URL and require the requested page, result count and
one-based paging range to agree. The observed page size is 36 and may
change. The record year describes the item. Catalogue freshness is unknown.
The availability counts are search facets. Item references with digits
retain internal hyphens. Preserve straight quotes, apostrophes and ordinary
hyphens because changing them can change the matching records. Use
`--verbatim` to retain every character of a trimmed query.
Skip damaged entries and repeated references by position. If the title,
year, medium or online flag conflicts, omit all copies of that reference.
Reject pages whose verified records contradict the availability totals.
A non-empty page with no usable records is an error.

The fixture keeps one factual record and adjusts pagination, omitting
descriptions and thumbnails. Error codes are 2 for invalid input or out-of-range
pages, 4 for access refusals, 5 for fetch failures and 6 for unverifiable
responses.

Robots.txt blocks several named crawlers including ClaudeBot and Bytespider and specifies five seconds between requests for several other agents.

A verified empty listing exits 0. No records listed for this search. Other holdings are unknown.
