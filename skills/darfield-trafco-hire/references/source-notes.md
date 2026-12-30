# Darfield equipment hire source notes

- Authentication: none
- Last verified: 2026-12-27

[Trafco Hire Centre Limited](https://trafcohire.co.nz/pricing.html) publishes
one HTML guide. It asks for confirmation of current rates. The page has no
effective date or guaranteed update schedule. The sitemap's file modification
date does not establish when the rates changed. No caching.

Check the section links against the table headings and columns. Keep minimum,
half-day, full-day and notes fields separate. Scaffold and landscape tables
use different headers. Missing tables, pagination or changed headers fail.
An unreadable row is named and skipped if there are other usable rows.
The optional shop hours come from the three lines in the price page footer.
Search includes Notes for weekend, week and month rates and mileage charges.

The price list footer reserves all rights. No separate website terms found.
[Robots](https://trafcohire.co.nz/robots.txt) allows this path. The offline
sample retains just five factual price rows with labels, using synthetic
markup. It contains no customer details, graphics or site copy.

Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for the
live list. JSON envelopes use `scripts/provenance.py`.
