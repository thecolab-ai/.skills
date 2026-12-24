# Source notes

- Primary owner: Parliament of Australia
- Primary source: https://www.aph.gov.au/About_Parliament/Sitting_Calendar
- Data licence: CC BY-NC-ND 4.0 with exceptions
- Declared outbound hosts: www.aph.gov.au, static.aph.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

Follow the newest annual Sitting Calendar iCal link. The folder in its
URL can refer to an earlier year. Warn on a past calendar and reject one beyond
next year. This single download has no independent event total.

The file uses non-recurring all-day events. Convert the exclusive DTEND
to the final included day. Preserve event DTSTAMP in UTC as file metadata.
It is not the time of a sitting. latest_data is the schedule year. A
broken event makes coverage partial. The parser needs at least one
readable sitting. The fixture models the published format with invented
events due to copyright.

Parliament’s robots.txt disallows these pages for named crawlers including GPTBot and ChatGPT-User.
