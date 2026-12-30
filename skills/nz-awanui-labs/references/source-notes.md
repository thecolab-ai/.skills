# Source notes

- Primary owner: Awanui Labs
- Primary source: https://www.awanuilabs.co.nz/
- Data licence: © Awanui. Non-commercial terms reference a different host. See SKILL.md.
- Declared outbound hosts: www.awanuilabs.co.nz, loc.aphg.co.nz
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-27

GET the provider collection-centres page for notices and confirm its directory
identifier against the one used by the public map. The site's api.js loads
/wp-json/labtests/v1/collection-centres/ by website from loc.aphg.co.nz.
Canterbury uses for-patients/collection-centres/ for the directory and
collection-centre/ for individual pages. Verify each grouped entry against
map_data before local filtering. Skip inconsistent or duplicate IDs and
report any unmatched map entries. A partial list cannot verify a miss.
One JSON response covers the selected list. Total is before filtering.
The fixture uses the observed markup and JSON fields with synthetic values.

Addresses follow the directory fields with repeated separators and identical
city and region labels removed. Search accepts both the cleaned address
and the original joined fields so previously copied addresses still work.
Phone text can be a shared enquiries line.
The services, test_type, accessibility, location_type and payment_facilities
values come from the same directory record. A profile can omit the region shown
in the directory. Regional text is plain text from the introduction. Links
include local notice pages when present. External documents and forms are
outside scope. No update cadence is specified.

An empty map cannot establish directory coverage and exits 6. A miss with incomplete coverage exits 6.
Exit 2 means invalid input or no match on a complete, populated list, 4 blocked or rate limited, 5 upstream
failure, 6 unverifiable or inconsistent data.
