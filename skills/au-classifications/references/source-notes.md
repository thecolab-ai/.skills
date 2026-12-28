# Source notes

- Primary owner: Australian Classification
- Primary source: https://www.classification.gov.au/rss-feeds
- Data licence: Unknown; verify the source's reuse terms
- Declared outbound hosts: www.classification.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Use the category-specific feeds and the industry fields on canonical title
pages. The title search path is outside scope. The feeds are described as
daily, but a category can have long gaps. A local warning marks feeds
whose newest item is more than seven days old. No archive paging is offered.

The sample keeps the Footy Bash decision fields in trimmed XML and HTML.
Creator and publisher fields use placeholders. Source wording and numeric
codes are separate. Check scripts/test_contract.py offline and
scripts/smoke_test.py against the current film feed.

The site’s robots.txt excludes /search/ but allows the feeds and title pages used here.

Both category feeds returned 20 decisions. An intact category channel with no items exits 0. Classification remains unknown.
