# Source notes

- Primary owner: Stats NZ
- Primary source: https://www.stats.govt.nz/release-calendar/calendar-export
- Data licence: CC BY 4.0 unless otherwise stated
- Declared outbound hosts: www.stats.govt.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

The “Download ICS calendar file” link on the [calendar page](https://www.stats.govt.nz/release-calendar/) exports the whole upcoming list. There is no paging or external record count. The parser checks the calendar terminator, individual event fields and distinct UIDs. It cannot detect omissions already in a well-formed export.

Use DTSTART in Pacific/Auckland for each release. The DTSTAMP value in the verified file points to 1970 and cannot establish currency. No update time is inferred. Releases whose scheduled times have passed are filtered out locally. The command rejects an empty or wholly elapsed file.

Each title retains the reporting period as published. An event ID comes from the numeric part of UID. A blocked download is exit 4, a network outage is exit 5 and an unexpected calendar is exit 6.
