# Source notes

- Primary source: https://data.nt.gov.au/dataset/environment-protection-licenced-sites
- Other layer: https://data.nt.gov.au/dataset/waste-discharge-site-locations-for-environment-protection-licences-and-waste-discharge-licences
- Declared outbound hosts: data.nt.gov.au, ftp-dlrm.nt.gov.au
- Authentication: none
- Last verified: 2026-12-23

The NT Land Information System provides [environment protection site metadata](https://www.ntlis.nt.gov.au/metadata/export_data?type=html&metadata_id=B0E363B65D495058E0530101007F20AB)
and [discharge point metadata](https://www.ntlis.nt.gov.au/metadata/export_data?type=html&metadata_id=8F6E0089675B01FBE0530101007FEC53).
Both specify CC BY 4.0 and the attribution in SKILL.md. Site points indicate parcels.
The discharge metadata describes approximate positions within 50 metres and notes that some locations lack field verification.

Follow the public package link on each catalogue page. The portal disallows API crawling and requests a ten-second delay. No authentication or registration. Do not fetch licence documents. Metadata was checked on 23 December 2026.

The DBF header date denotes the export, with no stated time zone. Warn for exports more than 31 days old and reject dates after today in Darwin (ACST, UTC+09:30). This is a local freshness guard. Check record counts, IDs, field offsets, geometry and coordinate agreement. GDA94 points use the [EPSG:1150](https://epsg.io/1150) zero-translation approximation to WGS84. This is unsuitable for surveying.

The 23 December 2026 site export placed one record outside plausible NT longitude bounds in both the geometry and attributes. Withhold such coordinates and retain the other fields. The fixture trims fields and substitutes illustrative names and links.
