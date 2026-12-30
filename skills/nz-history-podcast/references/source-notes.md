# Source notes

- Primary owner: History of Aotearoa New Zealand
- Primary source: https://feeds.acast.com/public/shows/646b293a1848550012cb049c
- Data licence: Copyright as stated in the podcast feed. No open licence found.
- Declared outbound hosts: feeds.acast.com,sphinx.acast.com,www.itunes.com,historyaotearoa.com
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-27

One GET of the publisher's Acast RSS URL. Other declared domains are the
iTunes namespace, channel identity and media links. Never follow them in
the lookup. Legacy episode page links can return 404. Use the enclosure
URLs as printed. No release cadence guaranteed. No open reuse terms found.

Check feed identity, valid dates and unique audio. Check numbered sequence
and parts on intact feeds. With damaged items, report named skips and
fail on an unverified filter miss. Use the newest readable pubDate as
latest_data, even if a bonus or update.
Paging covers feed items only. There is no independent archive total.
feed_total counts all items including skips. returned counts readable matches. Missing tail
items and unnumbered omissions may be undetectable. Fixture trims two
entries and substitutes descriptions, credit and media IDs.

[RSS 2.0](https://www.rssboard.org/rss-specification#hrelementsOfLtitemgt) permits zero items.
The channel fixture trims the live metadata and omits the 206 items. An empty
feed must still identify the Acast generator, self link and channel description. Exit 2 invalid input or no match in a populated feed, 4 blocked or throttled, 5 unavailable,
6 incomplete or unexpected feed. Failures return empty results and error.
