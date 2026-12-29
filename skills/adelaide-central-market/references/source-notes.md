# Source notes

- Primary owner: Adelaide Central Market Authority
- Primary source: https://adelaidecentralmarket.com.au/trader-directory/
- Data licence: Unknown; verify the source's reuse terms
- Declared outbound hosts: adelaidecentralmarket.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

The public directory embeds the full `acmaTraders` search index as JSON. Read it without running JavaScript. At verification the 70 entries spanned six card pages of up to 12 items. The broader WordPress archive included expansion listings outside this index. Check page count and unique URLs, and report completeness only for the published index. There is no independent row total in that index.

Only follow the exact trader URL in the index after host and path checks. Check the profile canonical URL and name (allow typographic punctuation), then read the optional stall label (map link or plain span) and the Stall Hours section. Header trading hours apply to the market as a whole. Store numbers can include letters and ranges. Updates have no stated cadence. Both dates are from article:modified_time, with the selected page date in `meta.latest_data`. The JSON uses `scripts/provenance.py` and gives both indexed and returned counts. Treat missing days as a schema failure.

No access restriction for these paths was listed in [robots.txt](https://adelaidecentralmarket.com.au/robots.txt) when checked. Fixtures retain trimmed page structure with illustrative listings and no contact details.
