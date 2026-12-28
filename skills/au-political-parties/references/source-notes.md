# Source notes

- Primary owner: Australian Electoral Commission
- Primary source: https://www.aec.gov.au/Parties_and_Representatives/party_registration/Registered_parties/
- Data licence: © Commonwealth of Australia 2017, CC BY 4.0 with exceptions.
- Declared outbound hosts: www.aec.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-27

The AEC sometimes returns HTTP 404 even for its home page on cloud
connections. Try a home connection for a register page 404. A missing
linked JSON file still signals a source change.

The AEC's Register of political parties page loads one dated JSON
file via getJSON. Read the current file path on each run. Its Details
array contains parties with optional branches arrays. GeneratedOn
is a Unix timestamp in milliseconds. Check its Canberra calendar date
against the page update and reject future data. The page has no
separate record total or fixed publication schedule. Flag files older
than a year. No independent registration check is made.

Check IDs, names, date of registration and boolean parliamentary flags.
Use each listed entry's own logo and funding fields. The AEC shows
a blank registered logo for null logoDataUri and renders
electionFundingPayments as a preference. Omit the image and contact details.
Keep a readable branch when the parent name is damaged and report the parent skip.
Separate duplicate IDs and malformed rows from readable records. Count
entries seen before filtering. Keep branch list problems separate from
row skips because missing branch counts are unknown. No match in a populated register exits 2
or 6 if coverage is partial. Fixture trimmed from the AEC register,
© Commonwealth of Australia 2017, CC BY 4.0 with exceptions.

An empty Details array exits 6 even when the publication dates agree. Registration status remains unknown.
