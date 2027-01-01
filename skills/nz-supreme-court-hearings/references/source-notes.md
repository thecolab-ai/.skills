# Source notes

- Primary owner: Courts of New Zealand
- Primary source: https://www.courtsofnz.govt.nz/going-to-court/calendar/supreme-court
- Data licence: Crown copyright. Personal or in-house use. Ask for permission for other uses including commercial.
- Declared outbound hosts: www.courtsofnz.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

The Calendar navigation links to a single public HTML page. Fetch it once
and filter locally. The table of contents and month accordions must agree.
Each date heading starts a new group within its month. A group can have
multiple case number fields and summary link labels. In May 2027 these
labels disagreed for one listing when checked. No detail links are fetched.
Ignore names, panel members and separate fixture PDFs.

An unreadable date affects every case under that heading. A damaged
number or link affects only that entry. Duplicate number fields on the
same start date are ambiguous even when one summary link is damaged.
Exclude commented markup and skip visibly withdrawn or hidden fields.
Count skipped entries in `calendar_total`
and identify them by month, group and position within that group.
Unrecognisable grouping or no readable entries remains an error.

The latest updates line is a page-level date, with no stated cadence or
guarantee that the schedule is current. Do not equate retrieval with revision.
The fixture retains trimmed page structure with synthetic dates and numbers.
The [copyright notice](https://www.courtsofnz.govt.nz/utilities/copyright)
requires permission beyond personal or in-house copying. The calendar
path is outside the search restrictions listed in
[robots.txt](https://www.courtsofnz.govt.nz/robots.txt).
