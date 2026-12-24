# Source notes

- Primary owner: Australian Prudential Regulation Authority
- Primary source: https://www.apra.gov.au/registers
- Data licence: CC BY 4.0 with exceptions
- Declared outbound hosts: www.apra.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

The public index links directly to the single-page tables for
[general](https://www.apra.gov.au/registers/list-registered-general-insurers),
[life](https://www.apra.gov.au/registers/list-registered-life-insurers-and-friendly-societies)
and [health](https://www.apra.gov.au/registers/list-registered-private-health-insurers).
No fixed update frequency or source total is shown. Use the displayed Updated
date for latest_data. Never equate fetching today with a current licence.

The general register has two Commonwealth Steamship entries with different
notices and run-off years. Preserve both. Document dates in notice labels
can differ from row dates. Health uses one table per insurer. Restriction
text is flattened and omits generated list markers. No contact details are
returned. Counts cover only the tables seen. APRA may revise them without
notice.

Exit 2 means invalid input or no match. Network blocks including HTTP 429
exit 4, other network failures 5 and changed or incomplete tables 6.
The offline fixture is trimmed, reformatted HTML from the linked registers.
© Australian Prudential Regulation Authority 2024 under [APRA's terms](https://www.apra.gov.au/copyright).

APRA robots.txt excludes /search/ and /search? paths, which this command avoids.
