# Council schedules

- Authentication: none
- Last verified: 2026-12-23
Read a single unpaged HTML page per request. Warn when the published start falls outside the current July year in NZ local time. Each council can revise charges during the year.
Reject unfamiliar tables and unverified dates. Within an identified schedule,
report missing labels separately from skipped rows, including duplicates.
Keep only unambiguous amounts. The trimmed HTML fixtures keep
the table structure and field labels with synthetic amounts.

- [Upper Hutt City Council](https://www.upperhutt.govt.nz/council/fees-and-charges/Animal-management)
  publishes a separate dog impounding table. Omit disc, microchip and permit rows.
- [Whangārei District Council](https://www.wdc.govt.nz/Council/Council-documents/Fees-and-Charges/Animal-Fees)
  identifies the dog management table in its HTML summary. Check the fee year
  above the registration tables.
- [Tasman District Council](https://www.tasman.govt.nz/my-property/animal-control/dog-control-and-ownership)
  places the section 68 rows inside Dog Control Fees. Exclude collection without
  impoundment and euthanasia. The heading gives a start date only.

Use the personal non-commercial terms linked in [SKILL.md](../SKILL.md).

The council robots.txt files checked for Upper Hutt and Whangārei exclude other paths and set no delay for these fee pages.
