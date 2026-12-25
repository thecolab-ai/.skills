# Source notes

- Primary owner: New Zealand Psychologists Board
- Primary source: https://psychologistsboard.org.nz/search-register/
- Data licence: NZPB copyright, no open licence identified
- Declared outbound hosts: psychologistsboard.org.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

A public GET returns the DataTables array for PRTable. Pagination and
search are local to the page. Decode the JSON array without executing
JavaScript. Check column headings, unique registration numbers and the
APC display rule. At verification the Board rendered the start and expiry
only for the exact status “Registered, current practising certificate”.
Some other entries have dates in the array which the public table hides.
Never return those dates. Reject a current label outside the displayed
certificate range on the NZ lookup date. No refresh schedule was found.

Only public names, numbers, dates, status, scopes and presence of scope
conditions are returned. The fixture trims the table and display rules
and replaces the records with synthetic data.
