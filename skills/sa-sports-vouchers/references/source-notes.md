# Source notes

- Primary owner: Office for Recreation, Sport and Racing, Government of South Australia
- Primary source: https://www.sportsvouchers.sa.gov.au/find-a-club
- Data licence: Voucher directory reuse rights unconfirmed
- Declared outbound hosts: www.sportsvouchers.sa.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23
The public finder uses a single OData GET of orsv_publicproviderrecords
and filters locally. Omit provider website addresses and request the count
to detect truncation. No sign-in, session or voucher information is used.
The [program](https://www.sportsvouchers.sa.gov.au/) identifies the office
as administrator. The finder gives no update timestamp or schedule. Record
IDs distinguish identical labels and are used internally only.

On 23 December 2026 both queries returned the same 2,717 record IDs.
51 had null activity and ten had whitespace for location. The fixture
uses invented values because reuse rights are unconfirmed.
