# Property rates schedules

- Authentication: none
- Last verified: 2026-12-23

One official page per lookup. No address, login, payment or pagination.
Fetch current schedules on demand. Each council uses a July to June year
and publishes four instalments. Use NZ local dates at the July rollover.
Reject an old schedule and withhold individual dates outside the expected
quarter. Missing dates in a horizontal table cannot safely be realigned.

- [Hamilton City](https://hamilton.govt.nz/property-rates-and-building/rates/understandrates)
  repeats the short rating year and instalment number on each line. Keep
  the page update separate.
- [Upper Hutt City](https://www.upperhutt.govt.nz/council/Rates/How-and-when-to-pay)
  labels invoice issue months and due dates separately. Verify the
  heading and the start and end of the current year.
  [Upper Hutt terms](https://www.upperhutt.govt.nz/site-footer/Sub-Footer-Links/Terms-and-conditions/Terms-and-conditions)
  allow personal, informational and non-commercial use of council-owned
  content only. Third-party and protected material is excluded.
- [Tasman District](https://www.tasman.govt.nz/my-property/rates/rates-due-dates-and-penalties)
  uses a horizontal row of dates. Read only the table within the rates
  due section. The following penalty table repeats the column headings.

[Hamilton robots.txt](https://hamilton.govt.nz/robots.txt) sets a five-second
crawl delay. Wait at least five seconds between Hamilton requests. Search
and AI input are allowed, training and fine-tuning are prohibited
(`search=yes, ai-train=no, ai-input=yes`). Named bots and HTTP clients
including python-requests, Wget and Scrapy are disallowed sitewide.

See SKILL.md for each site's usage terms. The fixture retains calendar
facts only and uses synthetic markup. Run `scripts/test_contract.py`
offline and `scripts/smoke_test.py` for one live Tasman lookup.
JSON envelopes use `scripts/provenance.py`.
