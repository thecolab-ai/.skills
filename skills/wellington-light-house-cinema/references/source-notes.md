# Light House Cinema programme

- Source: https://www.lighthousecinema.co.nz/schedule
- Authentication: none
- Last verified: 2026-12-23
- Terms: https://www.lighthousecinema.co.nz/policy-pages/terms-of-use

One GET of the venue grid at /schedule/venue/{venue}/. Match the displayed
venue and film labels to the schedule and session attributes. Cross-check
local dates and times against the visible grid. If the index still starts from an earlier day, warn and match by calendar date while today remains on the grid. Read linked and plain start times. Count unreadable sessions across the grid before
selecting the day. Do not fetch booking links, images or descriptions.
The trimmed grid fixture uses substitute titles, IDs and screening data.
