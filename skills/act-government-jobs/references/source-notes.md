# Source notes

- Primary owner: Australian Capital Territory
- Primary source: https://www.jobs.act.gov.au/opportunities/all
- Data licence: ACT copyright, unaltered personal or internal non-commercial use only
- Declared outbound hosts: www.jobs.act.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Use one public HTML page, with the site's 20-second crawl delay between
runs. No pagination or independent total is published. Cross-check card
markers, distinct advert URLs, visible closing dates and data-closingDate.
Use data-advertisedDate for the posting date. The board updates as notices
change. Do not rely on the numeric sorting field for pay. It can hold a
placeholder even when the visible classification gives no salary.

The fixture trims a real card structure with placeholder labels and URL.
No vacancy copy or contact details are bundled. Copyright Australian
Capital Territory, https://www.jobs.act.gov.au/copyright .

Invalid or unmatched filters exit 2, missing Canberra time zone data 3,
blocked or limited access 4, network failure 5 and changed or incomplete listings 6.
A single unreadable advert with intact card boundaries is skipped.
Incomplete board structure, duplicate links and searches with no verified
matches on a partial board still fail. A null notes field means no visible
note on the card. Warn if all deadlines have passed.
