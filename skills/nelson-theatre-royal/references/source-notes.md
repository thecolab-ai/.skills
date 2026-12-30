# Source notes

- Primary owner: Theatre Royal Nelson
- Primary source: https://www.theatreroyalnelson.co.nz/
- Data licence: No open reuse licence found.
- Declared outbound hosts: www.theatreroyalnelson.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Programme cards have three same-show links for image, title and date.
Use the exact indexed URL to avoid earlier productions with similar names.
One GET for the programme, plus one after the crawl delay for details.
Match visible headings and Event structured data, then preserve each ticket's
description. Times come from the visible list. Fixtures use trimmed markup
with synthetic shows and prices. No links to ticket vendors are followed.

The venue’s robots.txt asks for three seconds between requests, including separate runs.

Read the contact pair directly following the box office hours. Match
the printed phone with the telephone link. Keep repeated time and price
rows separate so a missing field cannot shift the next performance or tier.
