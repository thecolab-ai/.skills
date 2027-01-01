# Source notes

- Primary owner: Podiatrists Board
- Primary source: https://podiatristsboard.org.nz/search-register/
- Data licence: © Podiatrists Board. All rights reserved.
- Declared outbound hosts: podiatristsboard.org.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Read one public Search Register page. It loads a complete DataTables
array into PRTable. Search this locally without executing page code.
The table converts one fee-related internal status to Registered, not
practising. Check that rendering rule and the table headers on each
request. The expanded entry displays qualification text and up to three
scopes with conditions. Preserve the qualifications as a single string.
Never expose embedded contact details, internal identifiers or hidden
certificate dates. The Board states its copy is updated regularly and
asks readers to contact it about inaccuracies.

The fixture uses the [register](https://podiatristsboard.org.nz/search-register/)
column headings and a trimmed representation of its table configuration.
Records and identifying values are synthetic. Conditions and undisplayed
fields are exercised with synthetic text only.
