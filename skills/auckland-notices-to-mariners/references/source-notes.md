# Source notes

- Primary owner: Auckland Transport
- Primary source: https://at.govt.nz/maritime-safety/local-notices-to-mariners
- Data licence: Auckland Transport copyright, personal non-commercial access. See source terms.
- Declared outbound hosts: at.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

One GET reads the accordion sections and checks the toggle and panel IDs.
The fixture retains trimmed AT page markup and factual dates with synthetic
notice wording. Text blocks are returned in order with whitespace normalised.
Each entry in `images` carries AT's `alt` and `caption` strings in page order. No image is fetched. The weekly summary link is taken from the same page. Warn when its date or the page edit date is over 14 days old. This local guard never establishes individual notice validity.

Input or no match on a populated page exits 2, access blocks 4, network failures 5 and changed
markup or future dates 6. See SKILL.md for AT access and copyright conditions.

A verified empty listing exits 0. No local notices listed. Navigation hazards unknown.
