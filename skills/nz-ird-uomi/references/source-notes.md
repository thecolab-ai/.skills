# Source notes

- Primary owner: Inland Revenue
- Primary source: https://www.ird.govt.nz/managing-my-tax/penalties-and-interest/interest-on-overpayments-and-underpayments
- Data licence: Crown copyright, CC BY 4.0
- Declared outbound hosts: www.ird.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

The fixture trims the public page to the rates heading, table and page
date. The parser checks column order, percentage signs, descending dates
and every start date present at verification. New rows can appear without
a code change. If IRD shortens the history, recheck coverage before use.

The [regulations' explanatory note](https://www.legislation.govt.nz/regulation/public/2025/0310/latest/LMS1553333.html)
states the annual units. No daily interest or penalties are calculated.
