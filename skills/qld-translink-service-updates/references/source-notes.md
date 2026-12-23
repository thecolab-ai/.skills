# Source and checks

- Authentication: none
- Last verified: 2026-12-23
[Service updates](https://translink.com.au/service-updates) links to the
[combined RSS](https://translink.com.au/service-updates/rss). One fetch reads
the entire document. No paging is advertised. `paging_complete` applies only
to that document. `feed_total` counts notices before filtering. `latest_data`
is the RSS channel pubDate, separate from the event dates in each summary.
`region_text` retains the third category, which may be incomplete or absent.
`services_shortened` detects visible ellipses only. A warning flags an elapsed
fully dated end time.

Reject empty or malformed feeds and unexpected paging (code 6). A local
freshness guard also rejects publication dates over six hours old or more
than five minutes ahead. Codes 4 and 5 indicate a block or an unavailable
source. The XML fixture follows the observed structure with invented notice
content and identifiers due to reuse restrictions.

Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for fixture
checks plus a live fetch. Both use Python 3.
