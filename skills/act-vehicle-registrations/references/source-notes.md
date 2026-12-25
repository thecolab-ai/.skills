# Source notes

- Primary owner: Access Canberra, ACT Government
- Primary source: https://www.data.act.gov.au/Transport/Total-vehicles-registered-in-the-ACT/x4hp-vihn
- Data licence: CC BY 4.0
- Declared outbound hosts: www.data.act.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

Use Socrata view x4hp-vihn and its public JSON resource. Compare
cachedContents counts including non-null counts for all four fields.
Socrata omits nulls and can also send explicit empty strings. Verify
the largest date and reject duplicate groups or a full 10,000-row page.
Monthly data older than 62 days triggers a warning.
An empty register exits 6, even with matching zero counts, because this portal
has answered that way for populated registers.
Unpublished groups or months in a populated register exit 2. The
metadata update is in UTC so its age check allows another calendar day.
The fixture is a selection of May 2024 and December 2026 records.

The ACT data portal’s robots.txt asks for one second between requests.
