# Source notes

- Primary owner: South Island Waves
- Primary source: https://southislandwaves.co.nz/
- Data licence: Station-specific download terms
- Declared outbound hosts: southislandwaves.co.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

The [map](https://southislandwaves.co.nz/) gets its
[buoy list](https://southislandwaves.co.nz/wp-json/waves/v1/list?type=all)
and offers a CSV download using a buoy ID and Unix start and end times.
Use only these GET requests. The directory can include older deployments
and sites with no recent readings. There is no independent row count.
Check the station ID and both UTC timestamp fields in the CSV.
Flag duplicate timestamps and skip both readings. CSV row numbers count
the header as one and ignore empty lines. Directory positions start at one.

Where the number of CSV values differs from the headings, keep the wave
fields before the verified ID and suppress the variable temperature fields.
Null also covers absent sensors, invalid numbers and sentinels such as -9999.
The CLI bounds numerical values as a parsing safeguard. Flags are raw codes.
The [project](https://southislandwaves.co.nz/about/) does not warrant the data.

The fixture selects public directory fields and two CSV rows. Attribution
for the Tasman Bay and Pegasus Bay extracts is University of Canterbury,
South Island Waves, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/),
as specified in their download notices. Other stations can have different terms.

The site’s robots.txt excludes WordPress administration and allows the public buoy and observation paths.
