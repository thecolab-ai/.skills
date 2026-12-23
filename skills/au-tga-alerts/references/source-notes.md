# Source notes

- Primary owner: Therapeutic Goods Administration
- Primary source: https://www.tga.gov.au/feeds/alert/market-actions.xml
- Data licence: Restricted Commonwealth copyright, see SKILL.md
- Declared outbound hosts: www.tga.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

TGA lists the feeds at https://www.tga.gov.au/news/email-subscriptions/rss-feeds.
The second feed is https://www.tga.gov.au/feeds/alert/safety-alerts.xml.
Each feed had 50 distinct links and returned identical bytes with ?page=1.
Both lists are partial. The parser checks the channel, item count, unique
links, dates and required fields. The conservative 120-day cutoff concerns
feed currency. Gaps between publications can occur.

Compared dates and titles against both TGA alert listings. The XML fixture
uses trimmed RSS structure with invented content. Do not redistribute
restricted TGA text. See SKILL.md for terms.
