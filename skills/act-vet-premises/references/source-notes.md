# Veterinary premises

- Primary source: https://www.data.act.gov.au/Plants-and-Animals/Register-of-ACT-Veterinary-Premises/5g9m-zdfa
- Authentication: none
- Last verified: 2026-12-23

The [dataset metadata](https://www.data.act.gov.au/api/views/5g9m-zdfa.json) gives the Board's own schedule and annual renewals. The CLI uses rowsUpdatedAt, checks the licence and field counts, then reads a single page from the [data endpoint](https://www.data.act.gov.au/resource/5g9m-zdfa.json) after a one-second delay. It checks row timestamps and unique portal row identifiers. It rejects over 500 rows and flags past expiries in Canberra time and snapshots older than 366 days. These limits are local safeguards.

The 18 September 2026 snapshot held 49 entries, including two without an address and two without a radiation licence value. The portal CSV also showed VP058 in Pialligo and Red Hill with different categories. The fixture contains three selected business entries under the licence in SKILL.md. The duplicate number test is synthetic.

The ACT data portal’s robots.txt asks for one second between requests.
