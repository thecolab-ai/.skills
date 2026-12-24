# Source notes

- Primary owner: SA Water
- Primary source: https://www.sawater.com.au/water-and-the-environment/safe-and-clean-drinking-water/your-drinking-water-profile
- Data licence: No explicit download licence found. See SKILL.md.
- Declared outbound hosts: www.sawater.com.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

Discover the versioned suburb and performance JSON links from the profile page.
Like the form, match System to _SystemName and retain every possible supply.
Combine repeated suburb/postcode pairs per system. The mapping has no date.
Only systems listed in the suburb index are searchable. Full files have no
paging and both end with a single blank CSV record.

Use the performance file's Average_Value, Units, Comment and shared End_Date
(day/month/year). The source describes 12 months of testing and gives no
guaranteed refresh schedule here. Warn when the reporting period ended over 180 days ago. NA means the average is unavailable. Omitted
parameters remain unknown. The fixture retains two Aldinga Beach mappings
and their pH rows with commentary removed.

If both files hold only the blank closing record, the lookup succeeds with no
results and says that water quality is unknown. One empty file beside a populated
one exits 6. A place missing from a populated index exits 2, a block 4 and a
network failure 5.
