# Source notes

- Primary owner: Australian Athletics
- Primary source: https://www.athletics.com.au/event-calendar/
- Data licence: © Australian Athletics, all rights reserved.
- Declared outbound hosts: www.athletics.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Use the calendar's own date parameters and numbered pages. Require the
date controls to echo the request. The 19 December 2026 start filter
included a championship ending on the 20th. The 20th alone did not.
The calendar can display repeated entries with different internal IDs,
such as Strive Program B on 29 January 2027. Do not infer extra starts.

The first page of January through April 2027 had 25 cards, the second
23. The fixture trims this second page to two cards without pagination,
graphics or third-party links. Some cards have malformed repeated HTTPS
prefixes. Omit those URLs and label the omissions. Never follow links
automatically. Source update cadence unknown.

The [calendar footer](https://www.athletics.com.au/event-calendar/) states
all rights reserved. The [robots file](https://www.athletics.com.au/robots.txt)
asks for a 10-second crawl delay. The CLI requests one page at a time.
