# Waste fee schedules

- Authentication: none
- Last verified: 2026-12-23
- Whangārei District Council https://www.wdc.govt.nz/Council/Council-documents/Fees-and-Charges/Rubbish-Disposal-Fees
- Horowhenua District Council https://www.horowhenua.govt.nz/Services/Home-Property/Rubbish-Recycling/Rubbish-Recycling-Fees-Charges
- Tasman District Council https://www.tasman.govt.nz/my-council/fees-and-charges

One public HTML request per lookup. No upstream paging observed. Terms linked in
SKILL.md restrict reuse. The fixtures retain reduced table structures with sample
prices and labels. Compare the section boundaries, headings, row counts, date,
spans and special conditions against the councils before updating the parser.
Only the local current fee year is accepted. At rollover the old page will fail.

The Levin header has a spelling error in the company name. Use the site heading,
keep the two price columns separate and treat merged fee cells as single charges.
Foxton and Shannon have a dual-rate cell. Tasman places landfill pricing and
business-plan notes after the last waste services entry. Stop at that boundary.

Errors are nonzero with JSON error details on request. Exit 2 means invalid
council or flags, 4 blocked or limited, 5 other network failure, 6 changed,
incomplete or out-of-period schedule.
