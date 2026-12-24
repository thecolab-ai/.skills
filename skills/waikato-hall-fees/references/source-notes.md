# Source notes

- Primary owner: University of Waikato
- Primary source: https://www.waikato.ac.nz/students/accommodation/hamilton/
- Data licence: Copyright University of Waikato. Prior written permission required for resale or redistribution.
- Declared outbound hosts: www.waikato.ac.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23
One GET reads the university's Hamilton hall page under
`halls-of-residence/` for the three mixed halls or
`halls-of-residence-self-catered/` for the other three. These are
domestic pages. No applications or payment schedules are accessed.

Match the heading and 2027 section, then read the weekly and total
rows in displayed column order. A combined 18 / 37 column gives two
totals in that order. The consistency check only flags disagreement.
The separate costs table supplies labels and amounts, excluding the
details column. Some details span two rows. NZD follows the NZ
university context. The source shows dollar signs. The page timestamp
is dateModified, with no stated update interval. The test fixture uses
the table structure with invented names and amounts.

Waikato robots.txt asks for ten seconds between requests, excludes /search/ and blocks named crawlers including GPTBot. Search and AI input are allowed, training is excluded.
