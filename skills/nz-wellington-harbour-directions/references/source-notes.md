# Source notes

- Primary owner: Greater Wellington Regional Council
- Primary source: https://www.gw.govt.nz/environment/harbours-and-coasts/harbourmaster-directions/
- Declared outbound hosts: www.gw.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-30

- Page: `https://www.gw.govt.nz/environment/harbours-and-coasts/harbourmaster-directions/`. Each direction is a `document-link` block with a heading, publication date, record page and PDF. The page's own "Updated" time is New Zealand time.
- Library: `https://www.gw.govt.nz/document-library/search?q=harbourmaster&sort=desc`, JSON. A record counts as a direction when its title has "Direction" and a number such as 5/2025.
- On 2026-12-30 the page listed six directions: 6/2026, 1C/2023, 4B/2024, 2/2026, 9A/2022 and 3/2019. The library also held 5/2025, 4A/2023, 3/2022 and 1/2021.
- `scripts/pdf_text.py` is a copy of the repository's standard-library PDF reader from `acvm-register-nz`. For all ten files its words matched those from a separate PDF library. Direction 5/2025 has three pages that are mostly drawings, and these are reported.
- Raised endings such as the "th" in "14th" come out of the PDFs as separate lines. They are dropped, so the text reads "14 November".
- The text is given as published, with the harbourmaster's name and office where they signed it.

Terms: CC BY 4.0 unless indicated otherwise, https://www.gw.govt.nz/your-council/legal/ . robots.txt disallows only `/admin`.
