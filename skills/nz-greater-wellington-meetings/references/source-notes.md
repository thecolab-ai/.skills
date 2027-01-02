# Source notes

- Primary owner: Greater Wellington Regional Council
- Primary source: https://www.gw.govt.nz/your-region/events-and-meetings/
- Declared outbound hosts: www.gw.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-30

## Calendar

`https://www.gw.govt.nz/your-region/events-and-meetings/?date-range=future-dates&start=0` (or `past-dates`), ten entries a page. `archive/YYYY/M/` gives one month. A next page exists only while the page holds `pagination__next`.

- The site's topic filter is not used. On 2026-12-30 its committee and council topics gave 28 upcoming entries, while 84 of the 102 calendar entries were meetings or workshops. The Public Transport, Regional Transport, Te Tiriti and Whitireia meetings carry other topics.
- Entries on the same day can swap places between two page requests, so one repeats and another is hidden. A page with a repeat is checked against an overlapping page; anything still missing is counted in `possibly_hidden`.
- Community events share the calendar. Entries are kept when the title, or a topic, names a council, committee, komiti, board, group or meeting.
- Up to 20 pages are read. Each takes two to three seconds.

## Document library

`https://www.gw.govt.nz/document-library/search?categories[]=Minutes&sort=desc` returns JSON with `results` and `meta.count`, at most 100 documents. There is no working page parameter, so older ones are read by asking again with `dateTo` set to the oldest date seen. The text search (`q`) matches any one of the words, in titles and summaries only, never inside PDFs: "metlink" finds none of the 412 minutes and "public transport" finds 364. The skill therefore does not offer it. The date filters use the published date shown to readers. A bad date is silently ignored by the site, so returned dates are checked.

On 2026-12-30: 412 minutes, 363 order papers, 151 agendas. Every one was read without a skip. Eight had a file name with another date than the title. One, published 2026-12-04 as Finance Risk and Audit Committee minutes, held the same file as the 22 September emergency management minutes. "Agenda" mostly holds workshop agendas and older order papers, and its newest was June 2026.

## Terms

CC BY 4.0 unless indicated otherwise: https://www.gw.govt.nz/your-council/legal/ . robots.txt disallows only `/admin`.
