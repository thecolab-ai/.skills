# Source notes

- Primary owner: Parks ACT
- Primary source: https://www.parks.act.gov.au/before-you-go/alerts
- Data licence: CC BY 4.0 with stated exceptions
- Declared outbound hosts: www.parks.act.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Read the HTML alert articles, compare their count with the navigation
badge and retain individual list items. On 24 December the badge counted
14 notices across 13 places. Warn if neither count matches the badge. Count unreadable items in the listed total and identify them by place and position. Preserve linked guidance without
fetching linked pages. Changed list structure, paging
or a missing list yields an error. A zero badge and an intact empty alerts panel together confirm zero listed notices. Access remains unknown. The page metadata date predates current
notices and is unsuitable for freshness checks.

The fixture keeps two articles from 23 December 2026 with a corresponding
trimmed count. © Australian Capital Territory. Run scripts/test_contract.py
offline and scripts/smoke_test.py for live verification. Respect the
three-second robots.txt crawl delay when making multiple requests.

The ACT parks robots.txt blocks GPTBot and asks other crawlers to wait three seconds between requests.
