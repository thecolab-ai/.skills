# Source notes

- Primary owner: Dreamworld
- Primary source: https://www.dreamworld.com.au/park-information/park-calendar/
- Data licence: © Coast Entertainment Operations Limited. Non-commercial use permitted. Commercial use requires Dreamworld permission.
- Declared outbound hosts: www.dreamworld.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

A single park calendar GET supplies both schedules. Join the page's JSON
script chunks in source order without executing JavaScript. Match each
park object by name and validate its own opening_hours list against park
ID, weekday and date. Require agreement between the published hours
sentence, the opening flag and the clock fields. Repeated dates exclude every affected entry. A malformed daily record
is identified by park, position and date when available. Read last entry directly
from the sentence. Do not derive it from closing time.

The JSON-LD WebPage date describes the page. It can predate new schedule
records. The daily calendar does not establish whether conditional
seasonal banners, special events or attraction closures apply. The test
fixture retains two reduced records with invented times.

Two intact empty schedules return no hours and leave opening status unknown.
An expired calendar is skipped when the other park supplies verifiable hours.
