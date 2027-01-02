# Source notes

- Primary owner: Public Service Commission Te Kawa Mataaho
- Primary source: https://www.publicservice.govt.nz/data/data-releases-calendar
- Data licence: CC BY 4.0 (https://www.publicservice.govt.nz/terms-and-conditions-copyright)
- Declared outbound hosts: www.publicservice.govt.nz
- Access mode: html-readonly (one page)
- Authentication: none
- Last verified: 2026-12-30 (page dated 15 December 2026, eight releases to 10 June 2027)

## Page

A heading, "Public Service data releases from January 2027 – June 2027", then a table with Release month, Data releases and
Provisional publication date. There is no `robots.txt` (404).

- Dates are printed as "Thursday 28 January". The year comes from the months the heading covers, and the weekday must
  agree with it. If it does not, the date is returned as null with the reason.
- The month cell is blank on repeat rows in the same month, so it is not used.
- A heading whose months cannot be read is an error, because no year would be safe.

## Checked on 30 December 2026

All eight rows read, and all eight weekdays agree with their dates in 2027.

## Tests

`calendar.html` is the live page's date, heading and table, with inline styles removed. The tests set the clock.
