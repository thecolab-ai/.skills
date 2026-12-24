# Source notes

- Primary owner: New Zealand Qualifications Authority
- Primary source: https://www.nzqa.govt.nz/providers/index.do
- Data licence: NZQA copyright. CC BY 4.0 with exceptions. Apply to NZQA for commercial use.
- Declared outbound hosts: www.nzqa.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

The public provider form uses GET /providers/results.do with blank nameQuery and
all other filters at their defaults. The providerTable contains all displayed
location rows. Verify headers and the full count before filtering locally.
Preserve signed IDs. A negative agency ID can lack organisation and location
numbers on its linked profile.

The details.do link carries an opaque providerId. Check the final URL and any
qualification or consent reference against this ID. Some school pages have
neither reference. Read only the profile heading, organisation and location
numbers, first registration date, Code statement and provider category.
No contact fields or personal data in fixtures. No refresh schedule found.
NZQA disclaims any guarantee of accuracy and currency. See SKILL.md for
terms and errors. The fixture trims the two page types and replaces identifiers,
names and location values. The empty location and optional profile sections
reflect real omissions.
