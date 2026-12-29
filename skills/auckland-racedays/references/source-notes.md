# Source notes

- Primary owner: Auckland Thoroughbred Racing
- Primary source: https://www.aucklandracing.co.nz/racedays-events/
- Data licence: © Auckland Thoroughbred Racing Inc. No open licence identified.
- Declared outbound hosts: www.aucklandracing.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

One GET for the event list. The date filter follows one canonical /racedays/
link and checks venue, date and title against the card. The site's two short
venue identifiers map to the full names in the detail headers. No update
cadence or revision date is stated. latest_data is the largest returned
event date. A calendar with only past dates, changed time labels, pagination,
unexpected HTML, missing fields and blocked fetches fail closed.

See https://www.aucklandracing.co.nz/legal/ for website and attendance terms.
The calendar is public. Reuse rights remain with the publisher.
