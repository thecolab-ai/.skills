# Source notes

- Primary owner: Wallis Entertainment
- Primary source: https://wallis.com.au/sessions/
- Data licence: General information only. No open licence stated in the Wallis terms of use.
- Declared outbound hosts: wallis.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

The site's Today through day-six links use https://wallis.com.au/sessions/?d=1
with an integer offset. Use the date in each listing and reject any mismatch
with the selected Adelaide day. No update cadence is stated. The service may
time out on cloud networks. A residential request returned the schedule.

On a day with no listings, Wallis displays “No more films scheduled for the
selected day”. Today and Tomorrow have no printed dates, so check the first
dated navigation link (day two) against Adelaide's calendar. In this case
`latest_data` is the selected day, with no individual session dates available.

The HTML repeats the title, venue and time on a dated anchor. Read its
attributes only, ignoring the destination. The visible 12-hour clock must
agree with the site's 24-hour time plus AM/PM suffix. Each session has a
date wrapper and a visible time. Attribute icons and premium strips give
feature labels. Keep simultaneous screenings separate. There is no independent
control total for omitted films. The synthetic fixture follows the observed
layout without copying film listings. See https://wallis.com.au/terms-of-use/.
