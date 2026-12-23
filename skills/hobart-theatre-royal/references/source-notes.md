# Source notes

- Primary owner: Theatre Royal Hobart
- Primary source: https://www.theatreroyal.com.au/what-s-on
- Declared outbound hosts: www.theatreroyal.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Read one unfiltered HTML programme page. The site uses zero-based query offsets, with twelve shows on each non-final page. Validate the numbered navigation, show links, printed times against UTC time elements and the advertised performance counts. A missing venue label is possible. No cache or known update cadence.

Invalid page arguments exit 2, missing timezone data 3, blocked or rate-limited requests 4, network failures 5 and unverifiable or wholly past pages 6. Check `error.message` and any `retry_after` in JSON. A page beyond the programme may produce an upstream or verification failure.

[Theatre Royal terms](https://www.theatreroyal.com.au/terms-service) provide no open content licence. The fixture uses synthetic show data in trimmed markup.
