# Source notes

- Primary owner: Enterprise Motor Group
- Primary source: https://www.enterprisecars.co.nz/used-cars
- Data licence: Unknown. Copyright Enterprise Motor Group.
- Declared outbound hosts: www.enterprisecars.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Two public XML requests. Reject a split listings index and flag a sitemap
timestamp older than seven days. Stock lookup reads one additional
page. The site redirects /usedcar/ to /used-cars/ with the same vehicle path.
Check the original canonical URL, stock table, visible price and structured
offer. A missing price can appear as zero without product metadata.
Read mileage only from the main listing. No forms or estimates.

Fixtures use trimmed markup and illustrative listings. scripts/test_contract.py
runs offline. scripts/smoke_test.py also checks the live sitemap.
scripts/provenance.py supplies the common envelopes.

Enterprise robots.txt permits general search but disallows several named bots and AI training.

An empty sitemap or unreadable entries that may hide a match give exit 6. Stock is unknown.
