# Source notes

- Primary owner: Les Mills New Zealand
- Primary source: https://www.lesmills.co.nz/timetable
- Data licence: Personal non-commercial use only. See https://www.lesmills.co.nz/conditions-of-use.
- Declared outbound hosts: www.lesmills.co.nz
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-27

Read GetTimetableClubs and GetTimetableCards under
https://www.lesmills.co.nz/API/TimetablePage/ using the timetable’s
public GET parameters. Use the full clubs array. The separate numberOfClubs
value is 4 even with 12 club entries. The page renders className, siteName
and displayStartTime. A VIRTUAL title can have a false isVirtualClass flag.
Preserve displayed names. The public card template displays mainInstructorName and
secondaryInstructorName. Keep distinct instructor labels when grouping
otherwise identical cards. Omit member, booking and capacity fields.

Use the consecutive local dates returned for one club, which may extend
into the next year. Warn on a shifted calendar and reject uncovered dates.
List positions and available names of skipped cards with inconsistent clocks, club or status.
Missing rooms stay empty. Reject missing or unreadable feeds and blocked requests. Refresh interval unknown.
The fixture uses the trimmed response shape with example names and times.

A verified empty listing requires the known eight- or nine-date calendar
and consistent period and card arrays. It exits 0. A filter miss on a populated list still exits 2.

The empty fixture uses club 10 and searchClassCodes=ZZQXVZXQ. The unfiltered Lambton Quay calendar also covered 1 January 2027 with no cards on that date.
