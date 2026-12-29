# Source notes

- Primary owner: Penguin Books Australia
- Primary source: https://www.penguin.com.au/books
- Data licence: Personal reference only. https://www.penguin.com.au/terms-and-conditions
- Declared outbound hosts: www.penguin.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Use the public /books/ISBN route. If it resolves to another ISBN, only
follow the requested ISBN within the edition list. Confirm the canonical
URL, visible title, ISBN and date against the Book JSON-LD. Compare
visible page count and RRP to the structured fields before reporting them.
Require AUD for any price. Verify other editions against workExample by
ISBN, publication date and URL. Retain the selected edition if another
card is unreadable. Publication dates can change. Refresh schedule unknown.

A publisher 404 for the original ISBN is a no-match. Other 404s leave
the edition unknown. Blocks, failed requests and mismatched
editions are errors. No login, site search integrations, purchase links
or previews are used. The synthetic edition pair tests edition selection. The single-edition
fixture retains the empty workExample array for ISBN 9780241746905.
The 404 fixture keeps the title and headings returned for 9780000000002.
