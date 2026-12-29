# Go Bus Golden Bay sources

- Authentication: none
- Last verified: 2026-12-27
- GET https://gobusgoldenbay.co.nz/timetables/ for four directions. The printed stop counts, day labels and AM/PM columns must agree. Skip scripts and hidden planner data.
- GET https://gobusgoldenbay.co.nz/fares/ for standard and local fare matrices and the child table. Match both axes and keep the two matrices separate.
- Each command also reads https://gobusgoldenbay.co.nz/faq/ for the applicable conditions and discrepancies. Use each page's own article modification time. Reject incomplete, paged or future sources and warn on sources over 366 days old.
- Fixtures shorten stop lists and fare tables, with sample stops and abridged FAQ wording. The operator reserves rights in the source pages. No booking links, reviews or passenger details are retained.
