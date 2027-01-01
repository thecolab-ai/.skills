# Public property file schedules

- Authentication: none
- Last verified: 2026-12-27

One HTML page per council, no pagination or cache. Terms linked in SKILL.md.
Personal non-commercial use only. Trimmed fixtures keep source layouts with
synthetic amounts and timeframes.

- https://www.tasman.govt.nz/my-property/property-information/viewing-a-property-file
- https://www.mackenzie.govt.nz/rates-building-and-property/property-file-requests
- https://www.tauranga.govt.nz/building-and-development/building-and-resource-consents/before-you-start-a-building-project/property-information/property-files

Tasman repeats the file charges in two short tables and a combined schedule
including LIMs. Match each fee by label and require agreement across all
three copies of that fee. Report missing or disputed fees in skipped items
and retain other verified amounts. Keep the date of the
page modification separate from the effective date. Mackenzie uses a
July–June fee schedule. Refuse out-of-period dated fees. Tauranga publishes
undated prose under Fees and delivery, so omit latest_data. Check for the
end of each section and expected qualifiers. Report changed, incomplete
or unreachable pages as errors. Use scripts/test_contract.py offline and
scripts/smoke_test.py to check Tasman live.

Mackenzie’s robots.txt excludes administrative and special query paths outside this lookup.
