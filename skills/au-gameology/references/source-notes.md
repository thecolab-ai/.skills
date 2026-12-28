# Source notes

- Primary owner: Gameology
- Primary source: https://www.gameology.com.au/
- Data licence: Gameology terms, personal use only
- Declared outbound hosts: www.gameology.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Predictive search at /search/suggest.json is capped locally by requesting
five products. For one handle, use /products/{handle}.json for the AUD
price. The feed updated_at moved with successive requests, so it cannot
date the product. Confirm the handle, canonical page and first
displayed sale price at /products/{handle}. Warn on feed updates older
than 90 days and reject updates more than five minutes ahead. No fixed refresh schedule.

Read the five specification headings and primary button text. Ignore
quick views and machine availability flags. At verification Fantasy
Realms Egyptian Legends showed Pre-order and Q2 2027 despite an InStock
flag. Only the displayed labels are returned.

[Personal use terms](https://www.gameology.com.au/pages/terms-of-use)
apply. The fixtures retain trimmed markup structure with made-up values.
No descriptions, images or product catalogue are bundled.

The empty fixture is the full JSON reply to `q=zzqxv9002` on 26 December
2026 with a limit of five. Only the recorded empty products response
confirms no suggestions. A blank body or added error fields fail verification.
