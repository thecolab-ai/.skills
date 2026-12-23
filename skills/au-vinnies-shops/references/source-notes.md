# Source notes

- Primary owner: St Vincent de Paul Society Australia
- Primary source: https://www.vinnies.org.au/vinnies-shops
- Data licence: Non-commercial under the council terms in SKILL.md
- Declared outbound hosts: www.vinnies.org.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

The [regional directories](https://www.vinnies.org.au/vinnies-shops) give
names, addresses and links in a single HTML list. Verify every link against
the corresponding paths in [the sitemap](https://www.vinnies.org.au/sitemap.xml)
and use the XML lastmod timestamps. No guaranteed update cadence is stated.

Use the visible seven weekday rows and Public Holidays field from one
linked page. Base schedules in embedded data can differ from what a visitor
sees during holiday periods. Never infer accepted goods from directory flags.

Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for the
fixture and live checks. Fixtures retain factual address and hours fields
with a sample holiday value. A mismatch fails with exit 6, access refusal
with 4 and network failure with 5.
