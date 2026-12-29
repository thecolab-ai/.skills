# Source notes

- Primary owner: The Camp, Lake Hawea Holiday Park
- Primary source: https://thecamp.co.nz/accommodation/powered-sites/
- Data licence: No open licence identified
- Declared outbound hosts: thecamp.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Four public GETs. Check [sitemap](https://thecamp.co.nz/wp-sitemap-posts-page-1.xml)
lastmod for both site pages and terms. Compare the tariff edits using
their UTC offsets and keep the later original timestamp in latest_data.
Warn if any edit is older than a year. No stated refresh schedule.

Read the seasonal paragraphs before Summer Holidays Bookings, retaining the
guest basis and the distinction between ordinary and peak rates. Ignore
the unrelated social media feed. The terms have a separate deposit period
and the FAQ describes peak deposits differently. Neither sets the tariff
boundary. Return advertised overnight rates, selected conditions and shared
facility statements from the site descriptions. An empty facilities list
means the relevant wording was absent. Compare ranges across dash styles
and preserve the published season label. Reject redirects on all four reads.

Total counts source rate paragraphs across both pages. Skipped issues can
include missing periods and duplicates. Exit 2 for invalid input, 4 blocked,
5 upstream error and 6 for unverifiable shared conditions, dates, structure
or no readable rates. No pagination or cache.
