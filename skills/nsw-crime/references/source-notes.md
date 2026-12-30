# Source notes

- Primary owner: NSW Bureau of Crime Statistics and Research
- Primary source: https://bocsar.nsw.gov.au/statistics-dashboards/crime-and-policing/lga-excel-crime-tables.html
- Data licence: CC BY 4.0 with exceptions
- Declared outbound hosts: bocsar.nsw.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-27

The directory repeats the statewide workbook and includes an empty legacy
anchor. Follow labelled XLSX downloads only and deduplicate identical links.
Use Cootamundra-Gundagai from the file and worksheet for the directory's
"Cootamundra-Gandagai". The Regional New South Wales sheet says NSW Regional.

Read rows 8–20 for `major` or 8–70 for `offences` in the first sheet.
Row 71 has no counts or rates. Skip both rows when two labels coincide.
The note at A81 conflicts with the populated additional rate cells.
A82–A83 also warn that individual robbery categories are too small for
reliable rates. The expanded view flags both issues. Check the area and matching
reporting periods for count columns O and P and rate columns Y and Z.
Rates are shown to one decimal place. The code reads stored values without
evaluating formulas. Warn when the quarterly directory is over 125 days old or the latest annual period ended over six months ago.
These are client checks. An unverifiable sheet exits 6,
invalid queries exit 2, blocked requests 4 and network failures 5.

Source: NSW Bureau of Crime Statistics and Research. The sample contains
selected Blacktown workbook cells for the release ending September 2026,
extracted as JSON under the [department terms](https://dcj.nsw.gov.au/statements/copyright-and-disclaimer.html).

BOCSAR robots.txt excludes search and HTML pages with query strings, which this lookup avoids.
