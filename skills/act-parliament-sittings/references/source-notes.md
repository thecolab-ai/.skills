# Source notes

- Primary owner: ACT Legislative Assembly
- Primary source: https://www.parliament.act.gov.au/parliamentary-business/calendar
- Data licence: CC BY-NC-ND 4.0 with exceptions.
- Declared outbound hosts: www.parliament.act.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

The single calendar link has an explicit year and publication date.
Use the all-day VEVENT records. DTEND is exclusive in iCalendar. Subtract
one day to report the final local date. Keep the UTC DTSTAMP separate
from the publication date and retrieval time. Unfold continuation lines before
reading fields. Withhold events with unexpected recurrence or cancellation
fields and every event sharing a repeated UID, including rejected revisions.
Compare sitting week numbers against the HTML
index, which may display a week under two months and omits hearings.
The file supplies no event count or update frequency. Flag past calendar
years. Synthetic test events use the observed field layout.

Assembly robots.txt asks for at least 20 seconds between requests.

An empty week list or event file cannot confirm a schedule. It exits 6.
