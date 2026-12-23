# Source notes

- Primary owner: Australian Competition and Consumer Commission
- Primary source: https://www.productsafety.gov.au/recalls
- Data licence: CC BY 4.0 with exclusions (see SKILL.md)
- Declared outbound hosts: www.productsafety.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

The search page links to [RSS](https://www.productsafety.gov.au/rss/feed.xml/psa_recall?sort_by=accc_published_date).
The CLI uses that feed with the public query and date sort parameters. A second
page request repeated all 100 notice links during verification.

Dates are publication days. The RSS pubDate and embedded date carry different
times in UTC. The parser requires their calendar days to agree. Latest data is
the newest matching publication, even for historical searches. There is no feed
refresh timestamp. As a precaution an unfiltered feed over 45 days old fails.
