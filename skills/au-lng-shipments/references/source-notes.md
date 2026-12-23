# Source notes

- Primary owner: Australian Energy Market Operator (AEMO)
- Primary source: https://nemweb.com.au/Reports/Current/GBB/GasBBLNGShipments.CSV
- Data licence: AEMO Material may be used for any purpose with accurate attribution to AEMO and the material.
- Declared outbound hosts: nemweb.com.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

The [report guide, section 4.14](https://www.aemo.com.au/-/media/files/stakeholder_consultation/consultations/gas_consultations/2024/amendments-to-gbb-procedures-for-renewable-gas/decision/guide-to-gas-bulletin-board-reports-v23.pdf)
defines monthly LNG records and dates. ShipmentDate means departure at
these export plants. Import plants would use unloading start and need review.
VersionDateTime can precede departure. Keep dates only.

Read one CSV with no paging. Sort by shipment date because submissions
can arrive out of sequence. latest_data is the file's newest shipment
date. Reject a lag over 93 days as a local freshness check. Records have
no published completeness count. total counts rows in the selected month
before filtering, returned counts matching rows. Preserve three-place PJ
strings and use decimal summation. A changed roster, duplicate transaction,
future date, missing field or no matching reports fails closed.
